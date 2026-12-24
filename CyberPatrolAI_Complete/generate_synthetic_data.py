import csv
from pathlib import Path

rows = [
    {
        "complaint_id": "SYN-NCRP-0001",
        "reported_at": "2026-12-01T09:15:00",
        "crime_additional_information": "Complainant received an SMS claiming to be from a bank. The message referenced https://secure-example-bank.test/login and requested account verification. Reply contact: helpdesk@example.test.",
        "suspect_details": "Telegram handle @bank_help_demo; phone +91 90000 10001",
        "source": "SYNTHETIC_TRAINING_DATA"
    },
    {
        "complaint_id": "SYN-NCRP-0002",
        "reported_at": "2026-12-01T10:30:00",
        "crime_additional_information": "A social media advertisement promoted an investment page at http://quick-return-demo.test/offer. Payment was requested using demo.pay@upi.",
        "suspect_details": "Instagram profile https://instagram.com/demo_investment_page",
        "source": "SYNTHETIC_TRAINING_DATA"
    },
    {
        "complaint_id": "SYN-NCRP-0003",
        "reported_at": "2026-12-01T11:45:00",
        "crime_additional_information": "The caller shared a WhatsApp contact link https://wa.me/919000010003 and an email support@sample-service.test. They asked the complainant to open https://sample-service.test/support.",
        "suspect_details": "Phone 9000010003",
        "source": "SYNTHETIC_TRAINING_DATA"
    },
    {
        "complaint_id": "SYN-NCRP-0004",
        "reported_at": "2026-12-01T12:20:00",
        "crime_additional_information": "A job offer message mentioned careers-demo.test and asked for a registration fee through a payment link https://pay.example.test/request/12345.",
        "suspect_details": "Facebook page https://facebook.com/demo.jobs.page",
        "source": "SYNTHETIC_TRAINING_DATA"
    },
    {
        "complaint_id": "SYN-NCRP-0005",
        "reported_at": "2026-12-01T14:05:00",
        "crime_additional_information": "The same secure-example-bank.test address appeared in another message. It also listed contact bankverify@example.test and UPI ID verify.bank@upi.",
        "suspect_details": "Telegram channel @bank_alerts_demo",
        "source": "SYNTHETIC_TRAINING_DATA"
    },
    {
        "complaint_id": "SYN-NCRP-0006",
        "reported_at": "2026-12-01T15:10:00",
        "crime_additional_information": "A message included the domain demo-wallet.test, a QR payment instruction, and the number +91-90000-10006. No actual payment was made.",
        "suspect_details": "WhatsApp number 9000010006",
        "source": "SYNTHETIC_TRAINING_DATA"
    },
    {
        "complaint_id": "SYN-NCRP-0007",
        "reported_at": "2026-12-01T16:25:00",
        "crime_additional_information": "A separate synthetic report mentioned secure-examp1e-bank.test and secure-example-bank.example. These are deliberately constructed look-alike and suffix-variation examples for testing correlation only.",
        "suspect_details": "No additional suspect identifier supplied",
        "source": "SYNTHETIC_TRAINING_DATA"
    },
]

out = Path(__file__).parent / "data" / "synthetic_ncrp_complaints.csv"
out.parent.mkdir(exist_ok=True)
with out.open("w", newline="", encoding="utf-8") as f:
    writer = csv.DictWriter(f, fieldnames=list(rows[0].keys()))
    writer.writeheader()
    writer.writerows(rows)
print(f"Created {out} with {len(rows)} synthetic complaints.")
