from app.services.extractor import extract_indicators

def test_extracts_common_indicators():
    text = "Visit https://demo.test/login email help@demo.test UPI demo.pay@upi phone +91 9000010001"
    found = extract_indicators(text)
    types = {x["indicator_type"] for x in found}
    assert "url" in types
    assert "domain" in types
    assert "email" in types
    assert "upi_id" in types
    assert "phone" in types

def test_deduplicates_domain():
    found = extract_indicators("https://same.test/a and https://same.test/b")
    domains = [x["normalized_value"] for x in found if x["indicator_type"] == "domain"]
    assert domains.count("same.test") == 1
