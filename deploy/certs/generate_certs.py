"""Generate a local Root CA and LAN SAN TLS certificate for DARKMATTER HTTPS server."""

import argparse
from datetime import datetime, timedelta, timezone
import ipaddress
from pathlib import Path
import socket

from cryptography import x509
from cryptography.hazmat.primitives import hashes, serialization
from cryptography.hazmat.primitives.asymmetric import rsa
from cryptography.x509.oid import ExtendedKeyUsageOID, NameOID


def main():
    parser = argparse.ArgumentParser(description="Generate local Root CA and SAN server certificate for DARKMATTER.")
    parser.add_argument("--out-dir", default=str(Path(__file__).resolve().parent / "out"))
    parser.add_argument("--hosts", nargs="*", default=[], help="Additional hostnames or IP addresses for SAN")
    args = parser.parse_args()

    out = Path(args.out_dir)
    out.mkdir(parents=True, exist_ok=True)
    now = datetime.now(timezone.utc)

    # 1. Generate Root CA
    ca_key = rsa.generate_private_key(public_exponent=65537, key_size=2048)
    ca_subject = x509.Name([
        x509.NameAttribute(NameOID.ORGANIZATION_NAME, "DARKMATTER Enterprise Local CA"),
        x509.NameAttribute(NameOID.COMMON_NAME, "DARKMATTER Local Root CA"),
    ])
    ca_cert = (
        x509.CertificateBuilder()
        .subject_name(ca_subject)
        .issuer_name(ca_subject)
        .public_key(ca_key.public_key())
        .serial_number(x509.random_serial_number())
        .not_valid_before(now - timedelta(days=1))
        .not_valid_after(now + timedelta(days=1825))
        .add_extension(x509.BasicConstraints(ca=True, path_length=0), critical=True)
        .add_extension(
            x509.KeyUsage(
                digital_signature=True, key_cert_sign=True, crl_sign=True,
                key_encipherment=False, data_encipherment=False, content_commitment=False,
                key_agreement=False, encipher_only=False, decipher_only=False,
            ),
            critical=True,
        )
        .sign(ca_key, hashes.SHA256())
    )

    # 2. Generate Server Key & SAN Cert
    srv_key = rsa.generate_private_key(public_exponent=65537, key_size=2048)
    hostname = socket.gethostname()
    san_entries: list[x509.GeneralName] = [
        x509.DNSName("localhost"),
        x509.DNSName(hostname),
        x509.IPAddress(ipaddress.ip_address("127.0.0.1")),
    ]
    for h in args.hosts:
        h = h.strip()
        if not h:
            continue
        try:
            san_entries.append(x509.IPAddress(ipaddress.ip_address(h)))
        except ValueError:
            san_entries.append(x509.DNSName(h))

    srv_subject = x509.Name([
        x509.NameAttribute(NameOID.ORGANIZATION_NAME, "DARKMATTER Server"),
        x509.NameAttribute(NameOID.COMMON_NAME, args.hosts[0] if args.hosts else hostname),
    ])
    srv_cert = (
        x509.CertificateBuilder()
        .subject_name(srv_subject)
        .issuer_name(ca_subject)
        .public_key(srv_key.public_key())
        .serial_number(x509.random_serial_number())
        .not_valid_before(now - timedelta(days=1))
        .not_valid_after(now + timedelta(days=825))
        .add_extension(x509.BasicConstraints(ca=False, path_length=None), critical=True)
        .add_extension(x509.SubjectAlternativeName(san_entries), critical=False)
        .add_extension(x509.ExtendedKeyUsage([ExtendedKeyUsageOID.SERVER_AUTH]), critical=False)
        .sign(ca_key, hashes.SHA256())
    )

    (out / "darkmatter-root-ca.cer").write_bytes(ca_cert.public_bytes(serialization.Encoding.DER))
    (out / "darkmatter-root-ca.pem").write_bytes(ca_cert.public_bytes(serialization.Encoding.PEM))
    (out / "darkmatter-server.crt").write_bytes(srv_cert.public_bytes(serialization.Encoding.PEM))
    (out / "darkmatter-server.key").write_bytes(
        srv_key.private_bytes(
            encoding=serialization.Encoding.PEM,
            format=serialization.PrivateFormat.TraditionalOpenSSL,
            encryption_algorithm=serialization.NoEncryption(),
        )
    )

    thumbprint = srv_cert.fingerprint(hashes.SHA256()).hex().upper()
    (out / "server_thumbprint.txt").write_text(thumbprint, encoding="utf-8")
    print(f"Generated certificates in: {out}")
    print(f"Server Cert SHA-256 Thumbprint: {thumbprint}")


if __name__ == "__main__":
    main()
