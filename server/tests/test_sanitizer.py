from __future__ import annotations

import logging

import pytest
from pydantic import ValidationError

from iho.config import Settings
from iho.privacy_logging import install_privacy_logging
from iho.sanitizer import KINDS, Sanitized, SanitizerPolicy, sanitize


@pytest.mark.parametrize("value,kind", [
    ("529.982.247-25", "cpf"), ("52998224725", "cpf"),
    ("+55 (11) 91234-5678", "telefone"), ("+5511912345678", "telefone"),
    ("(21) 2345-6789", "telefone"), ("21 2345 6789", "telefone"),
    ("11912345678", "telefone"), ("55 11 91234-5678", "telefone"),
    ("4111 1111 1111 1111", "cartao"), ("4111-1111-1111-1111", "cartao"),
    ("4222222222222", "cartao"), ("4000000000000000006", "cartao"),
    ("User.Name+tag@GMAIL.COM", "email-pessoal"),
    ("a@yahoo.com.br", "email-pessoal"), ("a@icloud.com", "email-pessoal"),
    ("a@uol.com.br", "email-pessoal"), ("a@bol.com.br", "email-pessoal"),
    ("a@terra.com.br", "email-pessoal"), ("a@hotmail.com", "email-pessoal"),
    ("a@outlook.com", "email-pessoal"),
])
def test_patterns(value, kind):
    result = sanitize(f"Contato: {value}.")
    assert result.text == f"Contato: [{kind}]."
    assert dict(result.counts) == {k: int(k == kind) for k in KINDS}
    assert value not in repr(result)


@pytest.mark.parametrize("value", [
    "529.982.247-24", "52998224724", "111.111.111-11", "00000000000",
    "12.345.678/0001-95", "12345678000195", "04.252.011/0001-10", "04252011000110",
    "4111111111111112", "123456789012", "12345678901234567890",
    "+55 (20) 91234-5678", "(11) 1234-5678", "(11) 81234-5678",
    "ana@company.com", "52998224725@company.com", "a@gmail.com.example.org",
])
def test_nonmatches(value):
    assert sanitize(value).text == value
    assert not any(sanitize(value).counts.values())


@pytest.mark.parametrize("text", [
    "https://acme.slack.com/archives/C0BKKJFKAA2/p1791317556051169?thread_ts=1791228654.279309&cid=C0BKKJFKAA2",
    "thread_ts: 1791228654.279309",
    "ts=1789590979.643389",
    "<https://acme.slack.com/archives/C08KBV801A9/p1789992306517769?thread_ts=1789590979.643389|thread>",
])
def test_slack_timestamps_are_not_phones(text):
    assert sanitize(text).text == text
    assert not any(sanitize(text).counts.values())


@pytest.mark.parametrize("text,expected", [
    ("me liga no 1791228654 amanhã", "me liga no [telefone] amanhã"),
    ("thread_ts=1791228654.279309 fone (11) 98765-4321", "thread_ts=1791228654.279309 fone [telefone]"),
    ("https://wa.me/5511987654321", "https://wa.me/[telefone]"),
    ("ligue 11987654321.", "ligue [telefone]."),
])
def test_phones_next_to_slack_timestamps_are_still_redacted(text, expected):
    assert sanitize(text).text == expected


def test_combination_counts_and_idempotence():
    original = "CPF 529.982.247-25; fone (11) 91234-5678; cartão 4111111111111111; a@gmail.com b@gmail.com"
    result = sanitize(original)
    assert dict(result.counts) == {"cpf": 1, "telefone": 1, "cartao": 1, "email-pessoal": 2}
    assert sanitize(result.text).text == result.text
    assert not any(sanitize(result.text).counts.values())
    with pytest.raises(TypeError):
        Sanitized(original, {})
    with pytest.raises(TypeError):
        result.counts["cpf"] = 10
    with pytest.raises(AttributeError):
        result.text = original


def test_policy_overrides():
    policy = SanitizerPolicy(enabled_kinds={"email-pessoal"}, extra_personal_domains={" Mail.Example "},
                             allowlisted_emails={" KEEP@GMAIL.COM "}, allowlisted_domains={"YAHOO.COM"})
    result = sanitize("52998224725 keep@gmail.com a@yahoo.com b@mail.example c@gmail.com", policy)
    assert result.text == "52998224725 keep@gmail.com a@yahoo.com [email-pessoal] [email-pessoal]"
    assert result.counts["email-pessoal"] == 2
    assert sanitize("a@gmail.com", SanitizerPolicy(enabled_kinds=set())).text == "a@gmail.com"
    with pytest.raises(ValidationError):
        SanitizerPolicy(enabled_kinds={"typo"})


def test_company_config_from_environment(monkeypatch):
    monkeypatch.setenv("IHO_SANITIZER", '{"enabled_kinds":["cpf"],"other_path_prefixes":["wiki"],"extra_personal_domains":["mail.example"]}')
    settings = Settings(_env_file=None, dev_token="x" * 24, dev_user="a@example.com")
    assert settings.sanitizer.enabled_kinds == {"cpf"}
    assert settings.sanitizer.applies_to("raw/x.md")
    assert settings.sanitizer.applies_to("wiki/x.md")
    assert not settings.sanitizer.applies_to("wikipedia/x.md")
    for bad in ("../raw", "/raw", "wiki//other"):
        with pytest.raises(ValidationError):
            SanitizerPolicy(other_path_prefixes=[bad])


def test_logging_redacts_arguments_exceptions_and_omits_sdk_payload(caplog):
    install_privacy_logging()
    with caplog.at_level(logging.DEBUG):
        logging.getLogger("iho.audit").info("contact=%s", "a@gmail.com 529.982.247-25")
        logging.getLogger("mcp.server.lowlevel.server").debug("Received message: %s", {"query": "private search", "content": "encoded"})
        try:
            raise ValueError("card 4111111111111111")
        except ValueError:
            logging.getLogger("iho.audit").exception("failed for %s", "(11) 91234-5678")
    for original in ("a@gmail.com", "529.982.247-25", "4111111111111111", "(11) 91234-5678", "private search", "encoded"):
        assert original not in caplog.text
    assert "[email-pessoal]" in caplog.text and "[cartao]" in caplog.text


@pytest.mark.parametrize("length", range(13, 20))
def test_all_card_lengths(length):
    # Build a valid Luhn check digit for each supported length, including 14 digits.
    prefix = "4" + "0" * (length - 2)
    for check in range(10):
        number = prefix + str(check)
        digits = [int(c) for c in number[::-1]]
        total = sum((d * 2 - 9 if d > 4 else d * 2) if i % 2 else d for i, d in enumerate(digits))
        if total % 10 == 0:
            assert sanitize(number).text == "[cartao]"
            break
    else:
        pytest.fail("No Luhn digit")


def test_long_formatted_number_is_not_partially_redacted():
    number = "4111 1111 1111 1111 1111"
    assert sanitize(number).text == number
