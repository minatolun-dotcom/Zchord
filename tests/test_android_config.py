"""Focused tests for the Android network security config resource."""

import xml.etree.ElementTree as ET
from pathlib import Path

CONFIG = (
    Path(__file__).resolve().parent.parent
    / "web"
    / "android"
    / "app"
    / "src"
    / "main"
    / "res"
    / "xml"
    / "network_security_config.xml"
)


def _root():
    return ET.parse(CONFIG).getroot()


def test_base_config_disables_cleartext():
    base = _root().find("base-config")
    assert base is not None
    assert base.get("cleartextTrafficPermitted") == "false"


def test_domain_config_allows_cleartext_for_localhost():
    domain_config = _root().find("domain-config")
    assert domain_config is not None
    assert domain_config.get("cleartextTrafficPermitted") == "true"
    domains = domain_config.findall("domain")
    assert any((domain.text or "").strip() == "localhost" for domain in domains)


def test_domain_uses_inner_text_without_invalid_attributes():
    domains = _root().findall(".//domain")
    assert domains
    for domain in domains:
        assert "name" not in domain.attrib
        assert "cleartextTrafficPermitted" not in domain.attrib
