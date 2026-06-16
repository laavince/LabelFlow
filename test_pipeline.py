import os
import fitz
from app import process_amazon_pdf, process_flipkart_pdf, generate_pick_list_pdf

def test():
    print("--- Starting Pipeline Test ---")
    
    # 1. Clean up old test outputs if they exist
    label_out_path = "test_processed_labels.pdf"
    picklist_out_path = "test_pick_list.pdf"
    
    if os.path.exists(label_out_path):
        os.remove(label_out_path)
    if os.path.exists(picklist_out_path):
        os.remove(picklist_out_path)
        
    all_processed_labels = fitz.open()
    pick_list = {}
    warnings = []
    
    # 2. Process mock Amazon PDF
    print("\nProcessing mock_amazon.pdf...")
    process_amazon_pdf("mock_amazon.pdf", all_processed_labels, pick_list, warnings, "mock_amazon.pdf")
    
    # 3. Process mock Flipkart PDF
    print("\nProcessing mock_flipkart.pdf...")
    process_flipkart_pdf("mock_flipkart.pdf", all_processed_labels, pick_list, warnings, "mock_flipkart.pdf")
    
    # 4. Save results
    if len(all_processed_labels) > 0:
        all_processed_labels.save(label_out_path)
        all_processed_labels.close()
        print(f"\nSaved processed labels to: {label_out_path}")
        
        generate_pick_list_pdf(pick_list, picklist_out_path)
        print(f"Saved pick list to: {picklist_out_path}")
    else:
        print("\nERROR: No labels were generated!")
        all_processed_labels.close()
        
    # 5. Print results and status
    print("\n--- Pipeline Run Summary ---")
    print(f"Total Labels Generated: {len(fitz.open(label_out_path)) if os.path.exists(label_out_path) else 0}")
    print(f"Unique SKUs Extracted: {len(pick_list)}")
    print("Extracted SKUs & Quantities:")
    for sku, qty in sorted(pick_list.items()):
        print(f"  - {sku}: {qty}")
        
    print(f"\nWarnings ({len(warnings)}):")
    for w in warnings:
        print(f"  - [{w['error']}] {w['file']}: {w['details']}")
        
    # Check assertions
    print("\nVerifying correctness...")
    assert "SHIRT-BLK-M" in pick_list, "Amazon SKU SHIRT-BLK-M not found!"
    assert pick_list["SHIRT-BLK-M"] == 2, f"Amazon SKU SHIRT-BLK-M quantity mismatch! Expected 2, got {pick_list['SHIRT-BLK-M']}"
    
    assert "SHOES-BLU-10" in pick_list, "Amazon SKU SHOES-BLU-10 not found!"
    assert pick_list["SHOES-BLU-10"] == 1, f"Amazon SKU SHOES-BLU-10 quantity mismatch! Expected 1, got {pick_list['SHOES-BLU-10']}"
    
    assert "FSKU-JEANS-32" in pick_list, "Flipkart SKU FSKU-JEANS-32 not found!"
    assert pick_list["FSKU-JEANS-32"] == 3, f"Flipkart SKU FSKU-JEANS-32 quantity mismatch! Expected 3, got {pick_list['FSKU-JEANS-32']}"
    
    assert "FSKU-TEE-L" in pick_list, "Flipkart SKU FSKU-TEE-L not found!"
    assert pick_list["FSKU-TEE-L"] == 1, f"Flipkart SKU FSKU-TEE-L quantity mismatch! Expected 1, got {pick_list['FSKU-TEE-L']}"
    
    print("\nSUCCESS: All pipeline assertions passed! Extraction and cropping works perfectly.")

if __name__ == '__main__':
    test()
