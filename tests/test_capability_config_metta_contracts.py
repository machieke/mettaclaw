import os
import sys

ROOT = os.path.dirname(os.path.dirname(__file__))
SRC = os.path.join(ROOT, "src")
if SRC not in sys.path:
    sys.path.append(SRC)

import runtime as helper  # noqa: E402


def _read(path):
    with open(path, "r", encoding="utf-8") as handle:
        return handle.read()


def test_capcfg_helper_type_checks():
    assert helper.capcfg_is_string("abc") is True
    assert helper.capcfg_is_string(123) is False

    assert helper.capcfg_is_number(1) is True
    assert helper.capcfg_is_number("1.5") is True
    assert helper.capcfg_is_number("abc") is False

    assert helper.capcfg_is_boolean(True) is True
    assert helper.capcfg_is_boolean("false") is True
    assert helper.capcfg_is_boolean("nope") is False

    assert helper.capcfg_number_gte("4", 3) is True
    assert helper.capcfg_number_gte("2", 3) is False
    assert helper.capcfg_number_lte("2", 3) is True
    assert helper.capcfg_number_lte("4", 3) is False


def test_metta_backend_declares_required_builtins_and_migrations():
    metta_path = os.path.join(ROOT, "src", "capability_config.metta")
    text = _read(metta_path)

    assert '(capcfg-register-openai)' in text
    assert '(capcfg-register-ollama)' in text
    assert '(capcfg-register-telegram)' in text

    assert '(capcfg-next-version "llm" "openai" "1.0.0") "1.1.0"' in text
    assert '(capcfg-next-version "llm" "openai" "1.1.0") "1.2.0"' in text
    assert '(capcfg-next-version "llm" "ollama" "1.0.0") "1.1.0"' in text
    assert '(capcfg-next-version "channel" "telegram" "1.0.0") "1.1.0"' in text
    assert '(capcfg-next-version "channel" "telegram" "1.1.0") "1.2.0"' in text
