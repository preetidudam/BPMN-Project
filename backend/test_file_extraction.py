import io
import docx
import httpx

# Helper to create a simple PDF without complex dependencies using pypdfium / reportlab / basic pdf
def create_sample_pdf_bytes() -> bytes:
    # Minimal PDF creator
    try:
        from reportlab.pdfgen import canvas
        buf = io.BytesIO()
        c = canvas.Canvas(buf)
        c.drawString(50, 750, "Business Process: Employee Expense Reimbursement")
        c.drawString(50, 720, "An employee submits an expense claim form.")
        c.drawString(50, 700, "The department manager reviews the expense details.")
        c.drawString(50, 680, "If total amount is under $1000, finance automatically disburses payment.")
        c.drawString(50, 660, "If over $1000, the finance director provides secondary approval before payment.")
        c.drawString(50, 640, "Once payment is disbursed, the employee receives a confirmation notification.")
        c.save()
        return buf.getvalue()
    except ImportError:
        # Generate minimal valid PDF 1.4 stream
        text_content = (
            "BT /F1 12 Tf 50 700 Td (An employee submits an expense claim form.) Tj "
            "0 -20 Td (The department manager reviews the expense details.) Tj "
            "0 -20 Td (If approved, finance disburses payment.) Tj "
            "0 -20 Td (If rejected, notification is sent to the employee.) Tj ET"
        )
        stream_len = len(text_content)
        pdf_raw = (
            f"%PDF-1.4\n"
            f"1 0 obj <</Type /Catalog /Pages 2 0 R>> endobj\n"
            f"2 0 obj <</Type /Pages /Kids [3 0 R] /Count 1>> endobj\n"
            f"3 0 obj <</Type /Page /Parent 2 0 R /MediaBox [0 0 612 792] /Contents 4 0 R /Resources <</Font <</F1 5 0 R>>>>>> endobj\n"
            f"4 0 obj <</Length {stream_len}>> stream\n{text_content}\nendstream\nendobj\n"
            f"5 0 obj <</Type /Font /Subtype /Type1 /BaseFont /Helvetica>> endobj\n"
            f"xref\n0 6\n0000000000 65535 f \n0000000010 00000 n \n0000000060 00000 n \n0000000117 00000 n \n0000000236 00000 n \n0000000305 00000 n \n"
            f"trailer <</Size 6 /Root 1 0 R>>\nstartxref\n378\n%%EOF\n"
        )
        return pdf_raw.encode("latin-1")


def create_sample_docx_bytes() -> bytes:
    doc = docx.Document()
    doc.add_heading("Customer Order Fulfillment Process", 0)
    doc.add_paragraph("A customer places an order on the e-commerce website.")
    doc.add_paragraph("The inventory system checks item stock availability.")
    doc.add_paragraph("If in stock, the warehouse packs the products and shipping carrier arranges pickup.")
    doc.add_paragraph("If out of stock, customer support notifies the buyer and offers a refund or backorder.")
    doc.add_paragraph("Once carrier delivers the package, order is marked completed.")
    
    buf = io.BytesIO()
    doc.save(buf)
    return buf.getvalue()


def test_file_extraction():
    print("=" * 70)
    print("TESTING FILE UPLOADS: PDF & DOCX BPMN EXTRACTION")
    print("=" * 70)

    # 1. Test DOCX Upload
    print("\n--- TEST 1: DOCX File Upload (/api/extract-file) ---")
    docx_bytes = create_sample_docx_bytes()
    files_docx = {
        'file': ('order_fulfillment.docx', docx_bytes, 'application/vnd.openxmlformats-officedocument.wordprocessingml.document')
    }
    
    try:
        r_docx = httpx.post("http://127.0.0.1:8001/api/extract-file", files=files_docx, timeout=60.0)
        print(f"DOCX Upload Status: {r_docx.status_code}")
        assert r_docx.status_code == 200, f"Failed: {r_docx.text}"
        data_docx = r_docx.json()
        print(f"Extraction Valid: {data_docx['valid']}")
        print(f"Tasks extracted: {len(data_docx['extracted_data']['tasks'])}")
        print(f"Events extracted: {len(data_docx['extracted_data']['events'])}")
        print(f"Gateways extracted: {len(data_docx['extracted_data']['gateways'])}")
        print(f"BPMN XML Generated: {len(data_docx['bpmn_xml'] or '')} bytes")
        assert len(data_docx['extracted_data']['tasks']) >= 2
        assert data_docx['bpmn_xml'] is not None
        print(">> DOCX File BPMN extraction PASSED!")
    except Exception as e:
        print(f"DOCX test error: {e}")
        return False

    # 2. Test PDF Upload
    print("\n--- TEST 2: PDF File Upload (/api/extract-file) ---")
    pdf_bytes = create_sample_pdf_bytes()
    files_pdf = {
        'file': ('expense_reimbursement.pdf', pdf_bytes, 'application/pdf')
    }
    
    try:
        r_pdf = httpx.post("http://127.0.0.1:8001/api/extract-file", files=files_pdf, timeout=60.0)
        print(f"PDF Upload Status: {r_pdf.status_code}")
        assert r_pdf.status_code == 200, f"Failed: {r_pdf.text}"
        data_pdf = r_pdf.json()
        print(f"Extraction Valid: {data_pdf['valid']}")
        print(f"Tasks extracted: {len(data_pdf['extracted_data']['tasks'])}")
        print(f"Events extracted: {len(data_pdf['extracted_data']['events'])}")
        print(f"BPMN XML Generated: {len(data_pdf['bpmn_xml'] or '')} bytes")
        assert data_pdf['bpmn_xml'] is not None
        print(">> PDF File BPMN extraction PASSED!")
    except Exception as e:
        print(f"PDF test error: {e}")
        return False

    # 3. Test Unsupported File Type Rejection
    print("\n--- TEST 3: Unsupported File Type Rejection ---")
    files_invalid = {
        'file': ('image.png', b'\x89PNG\r\n\x1a\nfake_image', 'image/png')
    }
    r_invalid = httpx.post("http://127.0.0.1:8001/api/extract-file", files=files_invalid, timeout=10.0)
    print(f"Invalid File Status: {r_invalid.status_code} (Detail: {r_invalid.json().get('detail')})")
    assert r_invalid.status_code == 400
    print(">> Invalid file rejection PASSED!")

    print("\n" + "=" * 70)
    print("ALL DOCUMENT UPLOAD & EXTRACTION TESTS PASSED 100%!")
    print("=" * 70)
    return True

if __name__ == "__main__":
    test_file_extraction()
