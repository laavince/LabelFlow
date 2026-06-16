import os
import re
import datetime
import shutil
from flask import Flask, request, render_template, jsonify, send_file
import fitz  # PyMuPDF

app = Flask(__name__)

# Directory Configurations
BASE_DIR = os.path.dirname(os.path.abspath(__file__))
UPLOAD_FOLDER = os.path.join(BASE_DIR, 'temp_uploads')
OUTPUT_FOLDER = BASE_DIR

app.config['UPLOAD_FOLDER'] = UPLOAD_FOLDER
os.makedirs(UPLOAD_FOLDER, exist_ok=True)

# Helper: Extract Amazon SKU/Qty from invoice text
def extract_amazon_sku_qty_from_invoice(text):
    results = []
    
    # 1. Search for ASIN + SKU inside parentheses using DOTALL to match across line breaks
    asin_sku_pattern = re.compile(r'\bB[A-Z0-9]{9}\s*\(\s*([\s\S]+?)\s*\)', re.DOTALL)
    skus = []
    for match in asin_sku_pattern.finditer(text):
        sku = match.group(1).replace('\n', ' ').strip()
        skus.append(sku)
        
    # 2. Search for all price lines and extract quantities
    # Price line pattern matches: Unit Price, optional Discount (e.g. -₹36.17), Quantity, Net Amount
    # We require decimal places (.XX) for the prices so it never matches sizes (like 36 or 38)!
    price_qty_pattern = re.compile(
        r'(?:₹|Rs\.?)?\s*\d+(?:,\d+)?\.\d{2}'               # unit price (e.g. ₹1,808.57)
        r'(?:\s+-\s*(?:₹|Rs\.?)?\s*\d+(?:,\d+)?\.\d{2})?'   # optional discount (e.g. -₹36.17)
        r'\s+(\d+)\s+'                                      # quantity (e.g. 1)
        r'(?:₹|Rs\.?)?\s*\d+(?:,\d+)?\.\d{2}'               # net amount (e.g. ₹1,772.40)
    )
    quantities = []
    for match in price_qty_pattern.finditer(text):
        qty = int(match.group(1))
        quantities.append(qty)
        
    # 3. Associate SKUs and quantities in order
    for idx in range(len(skus)):
        sku = skus[idx]
        qty = quantities[idx] if idx < len(quantities) else 1
        results.append((sku, qty))
        
    if results:
        return results

    # Fallback Strategy: if ASIN-SKU pattern did not yield anything
    lines = [line.strip() for line in text.split('\n') if line.strip()]
    sku_pattern = re.compile(r'(?:Seller SKU|SKU)\s*:\s*([A-Za-z0-9\-_]+)', re.IGNORECASE)
    qty_pattern = re.compile(r'(?:Qty|Quantity|QTY)\s*:\s*(\d+)', re.IGNORECASE)
    
    for i, line in enumerate(lines):
        sku_match = sku_pattern.search(line)
        if sku_match:
            sku = sku_match.group(1)
            qty = 1
            found_qty = False
            for offset in range(-3, 4):
                idx = i + offset
                if 0 <= idx < len(lines):
                    qty_match = qty_pattern.search(lines[idx])
                    if qty_match:
                        qty = int(qty_match.group(1))
                        found_qty = True
                        break
            if not found_qty:
                words = line.split()
                sku_idx = -1
                for w_idx, w in enumerate(words):
                    if sku in w:
                        sku_idx = w_idx
                        break
                if sku_idx != -1:
                    for w in words[sku_idx+1:]:
                        w_clean = w.strip(':,()')
                        if w_clean.isdigit() and 1 <= int(w_clean) <= 100:
                            qty = int(w_clean)
                            break
            results.append((sku, qty))
            
    if results:
        return results

    # General fallback
    potential_sku_re = re.compile(r'\b[A-Z0-9\-_]{5,30}\b')
    for i, line in enumerate(lines):
        if any(kw in line.upper() for kw in ['TOTAL', 'PRICE', 'TAX', 'RATE', 'SGST', 'CGST', 'IGST', 'GST', 'INVOICE', 'ORDER', 'PAGE', 'DATE', 'RUPEES', 'INR', 'AUTHORIZED', 'SIGNATURE']):
            continue
            
        words = line.split()
        for w_idx, word in enumerate(words):
            word_clean = word.strip(':,()')
            if potential_sku_re.match(word_clean) and not word_clean.isdigit():
                # Check for quantity in the same line
                qty = None
                for w in words[w_idx+1:]:
                    w_c = w.strip(':,()')
                    if w_c.isdigit() and 1 <= int(w_c) <= 10:  # restrict fallback qty to max 10 to avoid size matching
                        qty = int(w_c)
                        break
                        
                # Check next line for quantity
                if qty is None:
                    if i + 1 < len(lines):
                        next_words = lines[i+1].split()
                        for nw in next_words:
                            nw_c = nw.strip(':,()')
                            if nw_c.isdigit() and 1 <= int(nw_c) <= 10:
                                qty = int(nw_c)
                                break
                                
                if qty is None:
                    qty = 1 # Default fallback quantity
                    
                results.append((word_clean, qty))
                break
                    
    unique_results = []
    seen = set()
    for item in results:
        if item[0] not in seen:
            unique_results.append(item)
            seen.add(item[0])
            
    return unique_results

# Helper: Extract Flipkart SKU/Qty
def extract_flipkart_sku_qty(text, page=None):
    results = []
    
    # If page is provided, use layout-based extraction first
    if page:
        try:
            spans = []
            for block in page.get_text('dict')['blocks']:
                if 'lines' in block:
                    for line in block['lines']:
                        for span in line['spans']:
                            spans.append(span)
                            
            # Find QTY header
            qty_headers = [s for s in spans if s['text'].strip() == 'QTY' and 190 <= s['bbox'][0] <= 405]
            if qty_headers:
                qty_x0 = qty_headers[0]['bbox'][0]
            else:
                qty_x0 = 389.0  # default Flipkart QTY column start
                
            # Find rows with '|' (excluding header)
            for s in spans:
                if '|' in s['text'] and 190 <= s['bbox'][0] <= 405:
                    left = s['text'].split('|')[0].strip()
                    if left.upper() == 'SKU ID' or 'DESCRIPTION' in left.upper():
                        continue
                        
                    # Remove serial number prefix (e.g. '1 ', '2 ')
                    sku = re.sub(r'^\d+\s+', '', left).strip()
                    if not sku:
                        continue
                        
                    # Find quantity on the same vertical level
                    sku_y0 = s['bbox'][1]
                    row_qty = None
                    
                    # Look for a number near qty_x0 horizontally and near sku_y0 vertically
                    candidates = []
                    for s2 in spans:
                        text2 = s2['text'].strip()
                        if text2.isdigit():
                            val = int(text2)
                            dist_y = abs(s2['bbox'][1] - sku_y0)
                            dist_x = abs(s2['bbox'][0] - qty_x0)
                            if dist_y <= 5 and dist_x <= 15:
                                candidates.append((dist_y, val))
                    if candidates:
                        candidates.sort()
                        row_qty = candidates[0][1]
                    else:
                        # Check if the right side of the split has the quantity
                        parts = s['text'].split('|')
                        if len(parts) > 1:
                            right = parts[1].strip()
                            r_words = right.split()
                            if r_words and r_words[-1].isdigit():
                                row_qty = int(r_words[-1])
                                
                    if row_qty is None:
                        row_qty = 1
                        
                    results.append((sku, row_qty))
        except Exception:
            pass
            
    # Fallback to text-based extraction if layout-based failed or wasn't run
    if not results:
        lines = [line.strip() for line in text.split('\n') if line.strip()]
        
        # Strategy 1: Pipe split layout
        for i, line in enumerate(lines):
            if '|' in line:
                parts = line.split('|')
                left = parts[0].strip()
                if left.upper() == 'SKU ID' or 'DESCRIPTION' in left.upper():
                    continue
                words_left = left.split()
                if words_left and words_left[0].isdigit():
                    sku = " ".join(words_left[1:]).strip()
                    
                    qty = None
                    right = parts[1].strip()
                    words_right = right.split()
                    if words_right and words_right[-1].isdigit() and not words_right[-1].startswith('0'):
                        val = int(words_right[-1])
                        if 1 <= val <= 10:  # Restrict quantity to max 10 to avoid size matching
                            qty = val
                            
                    # Check next lines for quantity, but avoid size matching
                    if qty is None:
                        for offset in range(1, 4):
                            idx = i + offset
                            if idx < len(lines):
                                sub_line = lines[idx]
                                if sub_line.isdigit():
                                    val = int(sub_line)
                                    if 1 <= val <= 10:
                                        qty = val
                                        break
                    if qty is None:
                        qty = 1
                    results.append((sku, qty))
                    
    # Standard text match strategy fallbacks
    if not results:
        lines = [line.strip() for line in text.split('\n') if line.strip()]
        sku_pattern = re.compile(r'(?:Seller SKU|SKU)\s*:\s*([A-Za-z0-9\-_]+)', re.IGNORECASE)
        qty_pattern = re.compile(r'(?:Qty|Quantity|QTY)\s*:\s*(\d+)', re.IGNORECASE)
        for i, line in enumerate(lines):
            sku_match = sku_pattern.search(line)
            if sku_match:
                sku = sku_match.group(1)
                qty = 1
                for offset in range(-3, 4):
                    idx = i + offset
                    if 0 <= idx < len(lines):
                        qty_match = qty_pattern.search(lines[idx])
                        if qty_match:
                            qty = int(qty_match.group(1))
                            break
                results.append((sku, qty))
                
    # FSKU or uppercase hyphen pattern fallback
    if not results:
        lines = [line.strip() for line in text.split('\n') if line.strip()]
        for i, line in enumerate(lines):
            words = line.split()
            for w_idx, word in enumerate(words):
                word_clean = word.strip(':,()')
                if word_clean.startswith('FSKU') or (len(word_clean) >= 6 and '-' in word_clean and word_clean.isupper()):
                    if word_clean in ['FLIPKART', 'INVOICE', 'SHIPPING', 'LABEL', 'ORIGINAL', 'RETURN', 'ADDRESS']:
                        continue
                    qty = 1
                    if w_idx + 1 < len(words) and words[w_idx+1].isdigit():
                        qty = int(words[w_idx+1])
                    elif i + 1 < len(lines):
                        next_words = lines[i+1].split()
                        for nw in next_words:
                            nw_c = nw.strip(':,()')
                            if nw_c.isdigit() and 1 <= int(nw_c) <= 10:
                                qty = int(nw_c)
                                break
                    results.append((word_clean, qty))
                    break
                    
    if not results:
        candidates = re.findall(r'\b[A-Z0-9\-_]{6,25}\b', text)
        filtered = [c for c in candidates if c not in ['FLIPKART', 'INVOICE', 'SHIPPING', 'LABEL', 'ORIGINAL', 'RETURN', 'ADDRESS']]
        if filtered:
            results.append((filtered[0], 1))
            
    return results

# Helper: Generate Pick List PDF using PyMuPDF
def generate_pick_list_pdf(sku_dict, output_path):
    pick_doc = fitz.open()
    sorted_skus = sorted(sku_dict.items(), key=lambda x: x[0])
    
    def create_new_page(doc, page_num):
        p = doc.new_page(width=595, height=842) # A4 Size
        
        # Draw Dark Navy Header Banner
        p.draw_rect(fitz.Rect(0, 0, 595, 80), color=None, fill=(0.09, 0.12, 0.17))
        p.insert_text(fitz.Point(30, 45), "LABELFLOW - CONSOLIDATED PICK LIST", fontsize=16, fontname="hebo", color=(1,1,1))
        
        date_str = datetime.datetime.now().strftime("%d-%b-%Y %I:%M %p")
        p.insert_text(fitz.Point(30, 65), f"Generated: {date_str}  |  Page {page_num}", fontsize=9, fontname="helv", color=(0.7,0.7,0.7))
        
        # Table Headers
        p.draw_rect(fitz.Rect(30, 100, 565, 125), color=None, fill=(0.93, 0.94, 0.96))
        p.insert_text(fitz.Point(45, 117), "S.No", fontsize=10, fontname="hebo", color=(0.1,0.1,0.1))
        p.insert_text(fitz.Point(90, 117), "SKU Code", fontsize=10, fontname="hebo", color=(0.1,0.1,0.1))
        p.insert_text(fitz.Point(480, 117), "Total Qty", fontsize=10, fontname="hebo", color=(0.1,0.1,0.1))
        
        # Border around table header
        p.draw_line(fitz.Point(30, 100), fitz.Point(565, 100), color=(0.8,0.8,0.8), width=1)
        p.draw_line(fitz.Point(30, 125), fitz.Point(565, 125), color=(0.8,0.8,0.8), width=1)
        return p
    
    page_num = 1
    page = create_new_page(pick_doc, page_num)
    
    y = 142
    row_height = 28
    
    total_qty = 0
    total_items = 0
    
    for i, (sku, qty) in enumerate(sorted_skus):
        total_qty += qty
        total_items += 1
        
        # Page break check
        if y > 760:
            page_num += 1
            page = create_new_page(pick_doc, page_num)
            y = 142
            
        # Draw alternating background row
        if i % 2 == 1:
            page.draw_rect(fitz.Rect(30, y-18, 565, y+row_height-18), color=None, fill=(0.97, 0.97, 0.99))
            
        # Write Row Text
        page.insert_text(fitz.Point(45, y + 2), str(i+1), fontsize=10, fontname="helv", color=(0.3,0.3,0.3))
        page.insert_text(fitz.Point(90, y + 2), sku, fontsize=10, fontname="hebo", color=(0,0,0))
        page.insert_text(fitz.Point(495, y + 2), str(qty), fontsize=10, fontname="hebo", color=(0,0,0))
        
        # Bottom border for row
        page.draw_line(fitz.Point(30, y+row_height-18), fitz.Point(565, y+row_height-18), color=(0.9,0.9,0.9), width=0.5)
        y += row_height
        
    # Draw Summary Footer
    if y > 730:
        page_num += 1
        page = create_new_page(pick_doc, page_num)
        y = 142
        
    page.draw_rect(fitz.Rect(30, y+10, 565, y+50), color=None, fill=(0.93, 0.96, 0.93))
    page.draw_line(fitz.Point(30, y+10), fitz.Point(565, y+10), color=(0.7,0.85,0.7), width=1)
    page.draw_line(fitz.Point(30, y+50), fitz.Point(565, y+50), color=(0.7,0.85,0.7), width=1)
    
    summary_text = f"Summary:  {total_items} Unique SKUs  |  {total_qty} Total Items to Pick"
    page.insert_text(fitz.Point(45, y + 34), summary_text, fontsize=11, fontname="hebo", color=(0.1, 0.3, 0.1))
    
    pick_doc.save(output_path)
    pick_doc.close()

# Processing Logic: Amazon PDF
def process_amazon_pdf(file_path, all_processed_labels, pick_list, warnings, filename):
    try:
        doc = fitz.open(file_path)
    except Exception as e:
        warnings.append({"file": filename, "error": "Invalid PDF", "details": str(e)})
        return

    pages_info = []
    
    # 1. Extract details and classify each page
    for page_idx in range(len(doc)):
        page = doc[page_idx]
        text = page.get_text()
        
        text_lower = text.lower()
        page_type = 'unknown'
        if "tax invoice" in text_lower or "sold by :" in text_lower or "billing address :" in text_lower or "retail invoice" in text_lower or "triplicate for" in text_lower:
            page_type = 'invoice'
        elif "ship to:" in text_lower or "ship from:" in text_lower or "delivery station" in text_lower or "sortzone" in text_lower or "postage" in text_lower or "shipment wt" in text_lower:
            page_type = 'label'
        else:
            if len(text) < 700:
                page_type = 'label'
            else:
                page_type = 'invoice'
                
        # Extract Order ID
        order_id = None
        order_id_match = re.search(r'\d{3}-\d{7}-\d{7}', text)
        if order_id_match:
            order_id = order_id_match.group(0)
            
        pages_info.append({
            'index': page_idx,
            'type': page_type,
            'order_id': order_id,
            'text': text
        })
        
    pairs = []
    paired_indices = set()
    
    # Step 1: Pair by Order ID first (if present)
    invoices_by_order = {}
    labels_by_order = {}
    
    for p in pages_info:
        if p['order_id']:
            if p['type'] == 'invoice':
                invoices_by_order.setdefault(p['order_id'], []).append(p)
            else:
                labels_by_order.setdefault(p['order_id'], []).append(p)
                
    for order_id in set(list(invoices_by_order.keys()) + list(labels_by_order.keys())):
        invs = invoices_by_order.get(order_id, [])
        lbls = labels_by_order.get(order_id, [])
        
        if len(invs) == 1 and len(lbls) == 1:
            pairs.append({
                'label_idx': lbls[0]['index'],
                'invoice_idx': invs[0]['index'],
                'order_id': order_id,
                'label_text': lbls[0]['text'],
                'invoice_text': invs[0]['text']
            })
            paired_indices.add(lbls[0]['index'])
            paired_indices.add(invs[0]['index'])
            
    # Step 2: Sequential pairing for remaining adjacent pages
    i = 0
    while i < len(pages_info) - 1:
        p_curr = pages_info[i]
        p_next = pages_info[i+1]
        
        if p_curr['index'] not in paired_indices and p_next['index'] not in paired_indices:
            if p_curr['type'] == 'label' and p_next['type'] == 'invoice':
                order_id = p_next['order_id'] or p_curr['order_id']
                pairs.append({
                    'label_idx': p_curr['index'],
                    'invoice_idx': p_next['index'],
                    'order_id': order_id,
                    'label_text': p_curr['text'],
                    'invoice_text': p_next['text']
                })
                paired_indices.add(p_curr['index'])
                paired_indices.add(p_next['index'])
                i += 2
                continue
            elif p_curr['type'] == 'invoice' and p_next['type'] == 'label':
                order_id = p_curr['order_id'] or p_next['order_id']
                pairs.append({
                    'label_idx': p_next['index'],
                    'invoice_idx': p_curr['index'],
                    'order_id': order_id,
                    'label_text': p_next['text'],
                    'invoice_text': p_curr['text']
                })
                paired_indices.add(p_curr['index'])
                paired_indices.add(p_next['index'])
                i += 2
                continue
        i += 1
        
    # Step 3: Fallback sequential pairing for any leftover unpaired pages
    unpaired_labels = [p for p in pages_info if p['index'] not in paired_indices and p['type'] == 'label']
    unpaired_invoices = [p for p in pages_info if p['index'] not in paired_indices and p['type'] == 'invoice']
    
    while unpaired_labels and unpaired_invoices:
        lbl = unpaired_labels.pop(0)
        inv = unpaired_invoices.pop(0)
        order_id = inv['order_id'] or lbl['order_id']
        pairs.append({
            'label_idx': lbl['index'],
            'invoice_idx': inv['index'],
            'order_id': order_id,
            'label_text': lbl['text'],
            'invoice_text': inv['text']
        })
        paired_indices.add(lbl['index'])
        paired_indices.add(inv['index'])
        
    # Generate warnings for unpaired pages
    for p in pages_info:
        if p['index'] not in paired_indices:
            label_desc = f"Order: {p['order_id']}" if p['order_id'] else f"Page {p['index']+1}"
            warnings.append({
                "file": f"{filename} ({label_desc})",
                "error": "Unpaired Page",
                "details": f"Could not match this {p['type']} page with a corresponding label/invoice pair."
            })
            
    # Process paired labels and invoices
    for pair in pairs:
        lbl_idx = pair['label_idx']
        inv_text = pair['invoice_text']
        order_id = pair['order_id']
        
        # Extract items (SKU, Qty) from matching invoice
        skus_extracted = extract_amazon_sku_qty_from_invoice(inv_text)
        
        # Fallback warning if no SKU extracted
        if not skus_extracted:
            label_desc = f"Order: {order_id}" if order_id else f"Page {lbl_idx+1}"
            warnings.append({
                "file": f"{filename} ({label_desc})",
                "error": "SKU Missing",
                "details": "Could not identify SKU from invoice page."
            })
            
        # Create new 4x6 page
        new_page = all_processed_labels.new_page(width=288, height=432)
        
        # Scale original label to the top 288x390 region
        target_rect = fitz.Rect(0, 0, 288, 390)
        new_page.show_pdf_page(target_rect, doc, lbl_idx, keep_proportion=True)
        
        # Draw white background box at the bottom margin
        new_page.draw_rect(fitz.Rect(0, 390, 288, 432), color=None, fill=(1,1,1))
        
        sku_str = "SKU: MISSING"
        if skus_extracted:
            # Format as: SKU x Qty (e.g. SHIRT-BLK-M x 2)
            sku_str = "  |  ".join([f"{sku} x {qty}" for sku, qty in skus_extracted])
            # Update pick list
            for sku, qty in skus_extracted:
                pick_list[sku] = pick_list.get(sku, 0) + qty
                
        # Draw SKU text at the bottom
        text_rect = fitz.Rect(5, 392, 283, 430)
        fs = 9
        if len(sku_str) > 40:
            fs = 8
        if len(sku_str) > 70:
            fs = 7
        if len(sku_str) > 100:
            fs = 6
        new_page.insert_textbox(text_rect, sku_str, fontsize=fs, fontname="hebo", align=fitz.TEXT_ALIGN_CENTER, color=(0,0,0))
        
    doc.close()

# Processing Logic: Flipkart PDF
def process_flipkart_pdf(file_path, all_processed_labels, pick_list, warnings, filename):
    try:
        doc = fitz.open(file_path)
    except Exception as e:
        warnings.append({"file": filename, "error": "Invalid PDF", "details": str(e)})
        return
        
    for page_idx in range(len(doc)):
        page = doc[page_idx]
        text = page.get_text()
        
        # 1. Dynamic Split Detection: locate the top edge of any invoice blocks in the lower page region
        y_invoice_start = 390.0  # default Flipkart split y coordinate
        blocks = page.get_text('blocks')
        lower_blocks_y0 = []
        for b in blocks:
            # Look for blocks containing invoice keywords in the lower page area
            b_text = b[4].lower()
            if b[1] >= 350:  # y0 coordinate >= 350
                if any(kw in b_text for kw in ['tax invoice', 'sold by', 'billing address', 'shipping address', 'gross amount', 'hsn:', 'authorized signature']):
                    lower_blocks_y0.append(b[1])
        if lower_blocks_y0:
            y_invoice_start = min(lower_blocks_y0)
            
        # 2. Look for any horizontal dashed/dotted separator line (drawing paths) right above the invoice start
        y_crop_cap = y_invoice_start - 2  # default crop cap
        paths = page.get_drawings()
        for path in paths:
            r = path['rect']
            # If the drawing is a thin horizontal line segment near the invoice split
            if r.height <= 3 and r.width > 200:
                if y_invoice_start - 25 <= r.y0 <= y_invoice_start + 5:
                    # Crop above this dashed/dotted line
                    y_crop_cap = min(y_crop_cap, r.y0 - 2)
                    break
                    
        # 3. Detect card borders in the top region (above the crop cap)
        top_half_rects = []
        # From drawings
        for path in paths:
            r = path['rect']
            if r.y1 <= y_crop_cap and 10 <= r.y0 <= y_crop_cap:
                if r.width > 5 or r.height > 5:
                    if r.width < 580 or r.height < 800:
                        top_half_rects.append(r)
        # From text blocks
        for b in blocks:
            r = fitz.Rect(b[0], b[1], b[2], b[3])
            if r.y1 <= y_crop_cap and r.y0 >= 10:
                if b[4].strip():
                    top_half_rects.append(r)
                    
        if top_half_rects:
            x0 = min(r.x0 for r in top_half_rects)
            y0 = min(r.y0 for r in top_half_rects)
            x1 = max(r.x1 for r in top_half_rects)
            y1 = max(r.y1 for r in top_half_rects)
            
            crop_rect = fitz.Rect(max(0, x0 - 5), max(0, y0 - 5), min(595, x1 + 5), min(y_crop_cap, y1 + 2))
        else:
            # Fallback to standard crop box that cuts out standard margins and invoice
            crop_rect = fitz.Rect(190, 25, 405, y_crop_cap)
            
        page.set_cropbox(crop_rect)
        
        # 4. Extract SKU/QTY using page and text
        skus_extracted = extract_flipkart_sku_qty(text, page)
        if skus_extracted:
            for sku, qty in skus_extracted:
                pick_list[sku] = pick_list.get(sku, 0) + qty
        else:
            warnings.append({
                "file": f"{filename} (Page {page_idx+1})",
                "error": "SKU Missing",
                "details": "Could not find SKU or Quantity on the Flipkart label page."
            })
            
        # 5. Create new 4x6 page
        new_page = all_processed_labels.new_page(width=288, height=432)
        
        # Scale cropped Flipkart label to the top 288x390 region
        target_rect = fitz.Rect(0, 0, 288, 390)
        crop_w = crop_rect.width
        crop_h = crop_rect.height
        rot = 90 if crop_w > crop_h else 0
        new_page.show_pdf_page(target_rect, doc, page_idx, keep_proportion=True, rotate=rot)
        
        # Draw white background box at the bottom margin
        new_page.draw_rect(fitz.Rect(0, 390, 288, 432), color=None, fill=(1,1,1))
        
        sku_str = "SKU: MISSING"
        if skus_extracted:
            # Format as: SKU x Qty (e.g. FSKU-TEE-L x 1)
            sku_str = "  |  ".join([f"{sku} x {qty}" for sku, qty in skus_extracted])
            
        # Draw SKU text at the bottom
        text_rect = fitz.Rect(5, 392, 283, 430)
        fs = 9
        if len(sku_str) > 40:
            fs = 8
        if len(sku_str) > 70:
            fs = 7
        if len(sku_str) > 100:
            fs = 6
        new_page.insert_textbox(text_rect, sku_str, fontsize=fs, fontname="hebo", align=fitz.TEXT_ALIGN_CENTER, color=(0,0,0))
        
    doc.close()


@app.route('/')
def index():
    return render_template('index.html')

@app.route('/upload', methods=['POST'])
def upload_files():
    # Setup paths
    processed_labels_path = os.path.join(OUTPUT_FOLDER, 'Processed_Labels.pdf')
    pick_list_path = os.path.join(OUTPUT_FOLDER, 'Pick_List.pdf')
    
    # Clean old outputs if they exist
    if os.path.exists(processed_labels_path):
        os.remove(processed_labels_path)
    if os.path.exists(pick_list_path):
        os.remove(pick_list_path)
        
    # Recreate uploads folder to ensure a clean state
    if os.path.exists(UPLOAD_FOLDER):
        try:
            shutil.rmtree(UPLOAD_FOLDER)
        except Exception:
            pass
    os.makedirs(UPLOAD_FOLDER, exist_ok=True)
    
    amazon_files = request.files.getlist('amazon_files[]')
    flipkart_files = request.files.getlist('flipkart_files[]')
    
    if not amazon_files and not flipkart_files:
        return jsonify({"success": False, "message": "No files uploaded."}), 400
        
    all_processed_labels = fitz.open()
    pick_list = {}
    warnings = []
    
    amazon_count = 0
    flipkart_count = 0
    
    # Process Amazon Files
    for file in amazon_files:
        if file.filename == '':
            continue
        save_path = os.path.join(UPLOAD_FOLDER, file.filename)
        file.save(save_path)
        process_amazon_pdf(save_path, all_processed_labels, pick_list, warnings, file.filename)
        amazon_count += 1
        
    # Process Flipkart Files
    for file in flipkart_files:
        if file.filename == '':
            continue
        save_path = os.path.join(UPLOAD_FOLDER, file.filename)
        file.save(save_path)
        process_flipkart_pdf(save_path, all_processed_labels, pick_list, warnings, file.filename)
        flipkart_count += 1
        
    # Save the combined files if pages were processed
    total_labels_count = len(all_processed_labels)
    if total_labels_count > 0:
        all_processed_labels.save(processed_labels_path)
        all_processed_labels.close()
        generate_pick_list_pdf(pick_list, pick_list_path)
        
        # Clean up uploaded files
        try:
            shutil.rmtree(UPLOAD_FOLDER)
        except Exception:
            pass
            
        total_qty = sum(pick_list.values())
        unique_skus = len(pick_list)
            
        return jsonify({
            "success": True,
            "message": "Files processed successfully!",
            "stats": {
                "amazon_files": amazon_count,
                "flipkart_files": flipkart_count,
                "total_labels": total_labels_count,
                "unique_skus": unique_skus,
                "total_qty": total_qty
            },
            "warnings": warnings
        })
    else:
        all_processed_labels.close()
        return jsonify({
            "success": False,
            "message": "No valid labels were generated from the uploaded PDFs.",
            "warnings": warnings
        }), 400

@app.route('/download/labels')
def download_labels():
    path = os.path.join(OUTPUT_FOLDER, 'Processed_Labels.pdf')
    if os.path.exists(path):
        return send_file(path, as_attachment=True, download_name='Processed_Labels.pdf')
    return "Labels PDF not found. Please upload and process files first.", 404

@app.route('/download/picklist')
def download_picklist():
    path = os.path.join(OUTPUT_FOLDER, 'Pick_List.pdf')
    if os.path.exists(path):
        return send_file(path, as_attachment=True, download_name='Pick_List.pdf')
    return "Pick List PDF not found. Please upload and process files first.", 404

if __name__ == '__main__':
    # Run server locally on port 5000
    app.run(debug=True, port=5000)
