import pytest

from apps.jobs.normalize import classify, content_hash, dedupe_key, html_to_text, normalise_title, parse_location


@pytest.mark.parametrize(
    ("raw", "hint", "expected"),
    [
        ("Toronto, ON", "", ("Toronto", "ON", "CA", "onsite")),
        ("Toronto, Ontario, Canada", "", ("Toronto", "ON", "CA", "onsite")),
        ("Toronto", "", ("Toronto", "ON", "CA", "onsite")),
        ("Montréal, QC", "", ("Montreal", "QC", "CA", "onsite")),
        ("KAMLOOPS, British Columbia, Canada", "", ("Kamloops", "BC", "CA", "onsite")),
        ("Vancouver, BC", "", ("Vancouver", "BC", "CA", "onsite")),
        ("Vancouver, WA", "", ("Vancouver", "WA", "US", "onsite")),
        ("Remote - Canada", "", ("", "", "CA", "remote")),
        ("Remote (Canada)", "", ("", "", "CA", "remote")),
        ("Canada", "", ("", "", "CA", "unknown")),
        ("Ontario, Canada", "", ("", "ON", "CA", "unknown")),
        ("Hybrid - Toronto", "", ("Toronto", "ON", "CA", "hybrid")),
        ("Calgary, Alberta", "", ("Calgary", "AB", "CA", "onsite")),
        ("San Francisco, CA", "", ("San Francisco", "CA", "US", "onsite")),
        ("New York, NY, United States", "", ("New York", "NY", "US", "onsite")),
        ("New York City", "", ("New York", "NY", "US", "onsite")),
        ("Remote - US", "", ("", "", "US", "remote")),
        ("Remote, US", "", ("", "", "US", "remote")),
        ("Seattle, Washington", "", ("Seattle", "WA", "US", "onsite")),
        ("Washington, DC", "", ("Washington", "DC", "US", "onsite")),
        ("USA - Austin, TX", "", ("Austin", "TX", "US", "onsite")),
        ("Toronto, ON; Vancouver, BC", "", ("Toronto", "ON", "CA", "onsite")),
        ("Singapore, Singapore; Toronto, ON", "", ("Toronto", "ON", "CA", "onsite")),
        ("Singapore, Singapore", "", ("", "", "", "unknown")),
        ("London", "", ("", "", "", "unknown")),
        ("London, ON", "", ("London", "ON", "CA", "onsite")),
        ("2 Locations", "", ("", "", "", "unknown")),
        ("Multiple Locations", "", ("", "", "", "unknown")),
        ("Remote", "", ("", "", "", "remote")),
        ("Toronto, ON", "remote", ("Toronto", "ON", "CA", "remote")),
        ("Waterloo, ON", "hybrid", ("Waterloo", "ON", "CA", "hybrid")),
        ("Vietnam, Hanoi", "", ("", "", "", "unknown")),
        ("", "", ("", "", "", "unknown")),
    ],
)
def test_parse_location(raw, hint, expected):
    loc = parse_location(raw, hint)
    assert (loc.city, loc.province, loc.country, loc.remote) == expected


@pytest.mark.parametrize(
    ("title", "expected"),
    [
        ("Software Engineer, Backend", "it"),
        ("Senior Front-End Developer", "it"),
        ("Full Stack Developer (React)", "it"),
        ("Data Scientist II", "it"),
        ("Machine Learning Engineer", "it"),
        ("Site Reliability Engineer", "it"),
        ("DevOps Engineer", "it"),
        ("Security Engineer, Cloud", "it"),
        ("IT Support Specialist", "it"),
        ("Help Desk Analyst", "it"),
        ("QA Automation Engineer", "it"),
        ("Product Designer", "it"),
        ("Engineering Manager, Payments", "it"),
        ("Database Administrator", "it"),
        ("iOS Developer", "it"),
        ("Civil Engineer, Transportation", "engineering"),
        ("Mechanical and Thermal Supply Base Engineer", "engineering"),
        ("Electrical Engineer (EIT)", "engineering"),
        ("Structural Engineer, P.Eng", "engineering"),
        ("Process Engineer", "engineering"),
        ("ASIC Design Engineer", "engineering"),
        ("Construction Project Engineer", "engineering"),
        ("Environmental Engineer", "engineering"),
        ("HVAC Technologist", "engineering"),
        ("Sales Engineer", "business"),
        ("Solutions Engineer, Enterprise", "business"),
        ("Account Executive 4", "business"),
        ("Financial Analyst", "business"),
        ("Senior Accountant", "business"),
        ("Product Manager, Growth", "business"),
        ("Talent Acquisition Partner", "business"),
        ("Retail Relationship Banker", "business"),
        ("Compliance Officer", "business"),
        ("Marketing Manager", "business"),
        ("Project Manager", "business"),
        ("Administrative Assistant", "admin"),
        ("Executive Assistant to the CEO", "admin"),
        ("Receptionist", "admin"),
        ("Data Entry Clerk", "admin"),
        ("Customer Service Representative", "admin"),
        ("Bank Teller", "admin"),
        ("Senior DFT Engineer", "engineering"),
        ("Principal Firmware Engineer", "engineering"),
        ("Embedded Software Engineer", "it"),
        ("Senior Data Governance Analyst", "it"),
        ("Personal Banking Associate", "business"),
        ("Mortgage Specialist", "business"),
        ("Bank Manager", "business"),
        ("Assistant Branch Manager", "business"),
        ("Remote Fraud Inbound Analyst, Bilingual (English/French)", "business"),
        ("Senior Business System Analyst - FICO Product Costing", "business"),
        ("Associate", None),
        ("Engineer", None),
        ("Registered Nurse", None),
    ],
)
def test_classify(title, expected):
    assert classify(title) == expected


def test_html_to_text_unescapes_and_keeps_paragraphs():
    escaped = "&lt;p&gt;We build &amp;amp; ship.&lt;/p&gt;&lt;ul&gt;&lt;li&gt;Python&lt;/li&gt;&lt;/ul&gt;"
    assert html_to_text(escaped) == "We build & ship.\n\nPython"
    assert html_to_text("<script>x()</script><p>Hi</p>") == "Hi"
    assert len(html_to_text("<p>" + "a" * 50_000 + "</p>")) == 20_000


def test_dedupe_key_ignores_suffixes_ids_and_case():
    a = dedupe_key("Acme Inc.", "Software Engineer (R-12345)", "Toronto")
    b = dedupe_key("ACME", "software engineer", "toronto")
    assert a == b
    assert dedupe_key("Acme", "Software Engineer", "Vancouver") != a


def test_normalise_title_drops_work_mode_suffix():
    assert normalise_title("Data Analyst - Remote, Canada") == "data analyst"


def test_content_hash_changes_with_content():
    assert content_hash("a", "b") != content_hash("a", "c")
