# SPDX-FileCopyrightText: 2026 Ajuntament de Rubí
# SPDX-License-Identifier: EUPL-1.2
from elecgestio_api.config import Settings


def test_no_ca_means_no_ssl_args():
    assert "ssl" not in Settings(DB_SSL_CA=None).connect_args()


def test_ca_verifies_chain_and_hostname_by_default():
    ssl = Settings(DB_SSL_CA="/run/certs/ca.pem").connect_args()["ssl"]
    assert ssl == {"ca": "/run/certs/ca.pem", "verify_mode": True, "check_hostname": True}


def test_verify_ca_mode_keeps_chain_verification():
    ssl = Settings(DB_SSL_CA="/run/certs/ca.pem", DB_SSL_VERIFY_HOSTNAME=False).connect_args()["ssl"]
    assert ssl["verify_mode"] is True
    assert ssl["check_hostname"] is False
