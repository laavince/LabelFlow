import fitz

def create_mock_amazon_pdf(output_path):
    doc = fitz.open()
    
    # --- ORDER 1: SHIRT-BLK-M (Qty 2) ---
    # Page 1: Amazon Label 1
    p1 = doc.new_page(width=288, height=432) # standard 4x6 label size
    p1.draw_rect(fitz.Rect(10, 10, 278, 422), color=(0,0,0), width=2)
    p1.insert_text(fitz.Point(30, 40), "AMAZON SHIPPING LABEL", fontsize=14, fontname="hebo")
    p1.insert_text(fitz.Point(30, 80), "Order ID: 403-1122334-5566778", fontsize=10, fontname="helv")
    p1.insert_text(fitz.Point(30, 100), "Ship To: Mrigank Shekhar", fontsize=10, fontname="helv")
    p1.insert_text(fitz.Point(30, 120), "Address: HSR Layout, Bangalore, Karnataka - 560102", fontsize=8, fontname="helv")
    p1.insert_text(fitz.Point(30, 150), "Tracking ID: AWB9876543210", fontsize=10, fontname="hebo")
    # Draw a mock barcode block
    p1.draw_rect(fitz.Rect(30, 170, 258, 250), color=None, fill=(0.1, 0.1, 0.1))
    p1.insert_text(fitz.Point(30, 270), "AWB9876543210", fontsize=10, fontname="helv", color=(0,0,0))

    # Page 2: Amazon Invoice 1 (scrambled order: invoice for order 1)
    p2 = doc.new_page(width=595, height=842) # A4 size
    p2.insert_text(fitz.Point(50, 50), "TAX INVOICE - RETAIL", fontsize=16, fontname="hebo")
    p2.insert_text(fitz.Point(50, 80), "Sold By: Cloudtail India Pvt Ltd", fontsize=10, fontname="helv")
    p2.insert_text(fitz.Point(50, 100), "Billing Address: Bangalore Office", fontsize=10, fontname="helv")
    p2.insert_text(fitz.Point(50, 130), "Order ID: 403-1122334-5566778", fontsize=10, fontname="hebo")
    p2.insert_text(fitz.Point(50, 150), "Invoice Number: IN-998822", fontsize=10, fontname="helv")
    p2.insert_text(fitz.Point(50, 170), "Invoice Date: 15-Jun-2026", fontsize=10, fontname="helv")
    # Table headers
    p2.draw_line(fitz.Point(50, 200), fitz.Point(545, 200), color=(0.5,0.5,0.5), width=1)
    p2.insert_text(fitz.Point(60, 215), "Product Details", fontsize=10, fontname="hebo")
    p2.insert_text(fitz.Point(300, 215), "Seller SKU", fontsize=10, fontname="hebo")
    p2.insert_text(fitz.Point(450, 215), "Qty", fontsize=10, fontname="hebo")
    p2.draw_line(fitz.Point(50, 225), fitz.Point(545, 225), color=(0.5,0.5,0.5), width=1)
    # Row
    p2.insert_text(fitz.Point(60, 245), "Premium Cotton Black Shirt - Size M", fontsize=9, fontname="helv")
    p2.insert_text(fitz.Point(300, 245), "SHIRT-BLK-M", fontsize=9, fontname="helv")
    p2.insert_text(fitz.Point(450, 245), "2", fontsize=9, fontname="helv")
    p2.draw_line(fitz.Point(50, 260), fitz.Point(545, 260), color=(0.8,0.8,0.8), width=0.5)

    # --- ORDER 2: SHOES-BLU-10 (Qty 1) ---
    # Page 3: Amazon Label 2
    p3 = doc.new_page(width=288, height=432)
    p3.draw_rect(fitz.Rect(10, 10, 278, 422), color=(0,0,0), width=2)
    p3.insert_text(fitz.Point(30, 40), "AMAZON SHIPPING LABEL", fontsize=14, fontname="hebo")
    p3.insert_text(fitz.Point(30, 80), "Order ID: 403-9988776-5544332", fontsize=10, fontname="helv")
    p3.insert_text(fitz.Point(30, 100), "Ship To: Sarah Connor", fontsize=10, fontname="helv")
    p3.insert_text(fitz.Point(30, 120), "Address: Sector 15, Noida, Uttar Pradesh - 201301", fontsize=8, fontname="helv")
    p3.insert_text(fitz.Point(30, 150), "Tracking ID: AWB1122334455", fontsize=10, fontname="hebo")
    p3.draw_rect(fitz.Rect(30, 170, 258, 250), color=None, fill=(0.1, 0.1, 0.1))

    # Page 4: Amazon Invoice 2
    p4 = doc.new_page(width=595, height=842)
    p4.insert_text(fitz.Point(50, 50), "TAX INVOICE - RETAIL", fontsize=16, fontname="hebo")
    p4.insert_text(fitz.Point(50, 130), "Order ID: 403-9988776-5544332", fontsize=10, fontname="hebo")
    # Table headers
    p4.draw_line(fitz.Point(50, 200), fitz.Point(545, 200), color=(0.5,0.5,0.5), width=1)
    p4.insert_text(fitz.Point(60, 215), "Product Details", fontsize=10, fontname="hebo")
    p4.insert_text(fitz.Point(300, 215), "SKU", fontsize=10, fontname="hebo")
    p4.insert_text(fitz.Point(450, 215), "Quantity", fontsize=10, fontname="hebo")
    p4.draw_line(fitz.Point(50, 225), fitz.Point(545, 225), color=(0.5,0.5,0.5), width=1)
    # Row (alternative label style to check regex robustness)
    p4.insert_text(fitz.Point(60, 245), "Running Shoes Blue - Size 10", fontsize=9, fontname="helv")
    p4.insert_text(fitz.Point(300, 245), "SHOES-BLU-10", fontsize=9, fontname="helv")
    p4.insert_text(fitz.Point(450, 245), "1", fontsize=9, fontname="helv")
    
    doc.save(output_path)
    doc.close()
    print(f"Mock Amazon PDF created at: {output_path}")

def create_mock_flipkart_pdf(output_path):
    doc = fitz.open()
    
    # Flipkart PDF: A4 page with Label in top half, invoice details in bottom half
    p1 = doc.new_page(width=595, height=842)
    
    # Top half (Label region)
    p1.draw_rect(fitz.Rect(10, 10, 585, 411), color=(0,0,0), width=2)
    p1.insert_text(fitz.Point(30, 40), "FLIPKART SHIPPING LABEL", fontsize=16, fontname="hebo")
    p1.insert_text(fitz.Point(30, 70), "AWB: FMPP1234567890", fontsize=11, fontname="hebo")
    p1.insert_text(fitz.Point(30, 100), "Seller SKU: FSKU-JEANS-32", fontsize=11, fontname="hebo")
    p1.insert_text(fitz.Point(30, 120), "Quantity: 3", fontsize=11, fontname="hebo")
    p1.insert_text(fitz.Point(30, 150), "Ship To: Rahul Sharma", fontsize=10, fontname="helv")
    p1.insert_text(fitz.Point(30, 170), "Delivery Address: Sector 62, Noida, UP - 201301", fontsize=9, fontname="helv")
    
    # Mock barcode
    p1.draw_rect(fitz.Rect(30, 210, 550, 300), color=None, fill=(0.15, 0.15, 0.15))
    
    # Bottom half (Invoice region, will be cropped out)
    p1.draw_line(fitz.Point(0, 421), fitz.Point(595, 421), color=(1,0,0), width=1) # Cut/Crop marker line
    p1.insert_text(fitz.Point(30, 460), "FLIPKART RETAIL INVOICE", fontsize=14, fontname="hebo")
    p1.insert_text(fitz.Point(30, 490), "Sold By: RetailNet", fontsize=9, fontname="helv")
    p1.insert_text(fitz.Point(30, 510), "Order Date: 14-Jun-2026", fontsize=9, fontname="helv")
    p1.insert_text(fitz.Point(30, 530), "Total Amount: Rs 1499.00", fontsize=9, fontname="helv")
    
    # Add a second page Flipkart label to verify multi-page cropping
    p2 = doc.new_page(width=595, height=842)
    p2.draw_rect(fitz.Rect(10, 10, 585, 411), color=(0,0,0), width=2)
    p2.insert_text(fitz.Point(30, 40), "FLIPKART SHIPPING LABEL 2", fontsize=16, fontname="hebo")
    p2.insert_text(fitz.Point(30, 70), "AWB: FMPP0987654321", fontsize=11, fontname="hebo")
    p2.insert_text(fitz.Point(30, 100), "SKU: FSKU-TEE-L", fontsize=11, fontname="hebo")
    p2.insert_text(fitz.Point(30, 120), "Qty: 1", fontsize=11, fontname="hebo")
    p2.insert_text(fitz.Point(30, 150), "Ship To: Priya Patel", fontsize=10, fontname="helv")
    
    # Mock barcode
    p2.draw_rect(fitz.Rect(30, 210, 550, 300), color=None, fill=(0.15, 0.15, 0.15))
    p2.insert_text(fitz.Point(30, 460), "FLIPKART RETAIL INVOICE 2", fontsize=14, fontname="hebo")
    
    doc.save(output_path)
    doc.close()
    print(f"Mock Flipkart PDF created at: {output_path}")

if __name__ == '__main__':
    create_mock_amazon_pdf("mock_amazon.pdf")
    create_mock_flipkart_pdf("mock_flipkart.pdf")
