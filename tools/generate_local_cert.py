"""Generate a private CA and HTTPS server certificate for a trusted local network."""
from __future__ import annotations

import argparse
import ipaddress
import os
import shutil
import subprocess
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]


def find_openssl() -> str:
    executable = shutil.which("openssl")
    if executable:
        return executable
    if os.name == "nt":
        git_openssl = Path(os.environ.get("ProgramFiles", "C:\\Program Files")) / "Git" / "usr" / "bin" / "openssl.exe"
        if git_openssl.is_file():
            return str(git_openssl)
    raise SystemExit("OpenSSL was not found. Install OpenSSL or Git for Windows and retry.")


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--ip", required=True, help="Computer's Wi-Fi IPv4 address, from ipconfig")
    parser.add_argument(
        "--output-dir",
        type=Path,
        default=ROOT / "certs",
        help="directory for generated keys/certificates (default: certs)",
    )
    args = parser.parse_args()

    try:
        ip_address = ipaddress.IPv4Address(args.ip)
    except ipaddress.AddressValueError:
        raise SystemExit("--ip must be a valid IPv4 address") from None

    cert_dir = args.output_dir
    if not cert_dir.is_absolute():
        cert_dir = ROOT / cert_dir
    cert_dir.mkdir(parents=True, exist_ok=True)
    files = [
        cert_dir / "ca-key.pem",
        cert_dir / "ca-cert.pem",
        cert_dir / "server-key.pem",
        cert_dir / "server-cert.pem",
    ]
    existing = [path.name for path in files if path.exists()]
    if existing:
        raise SystemExit(
            "Certificate files already exist: "
            + ", ".join(existing)
            + ". Back them up and remove them before generating a new local CA."
        )

    openssl = find_openssl()
    ca_key, ca_cert, server_key, server_cert = files
    request = cert_dir / "server.csr"
    serial = cert_dir / "ca-cert.srl"
    extensions = cert_dir / "server-ext.cnf"
    extensions.write_text(
        "\n".join(
            [
                "basicConstraints=critical,CA:FALSE",
                "keyUsage=critical,digitalSignature,keyEncipherment",
                "extendedKeyUsage=serverAuth",
                "subjectAltName=DNS:localhost,IP:127.0.0.1,IP:" + str(ip_address),
                "subjectKeyIdentifier=hash",
                "authorityKeyIdentifier=keyid,issuer",
                "",
            ]
        ),
        encoding="ascii",
    )

    try:
        subprocess.run(
            [
                openssl, "req", "-x509", "-newkey", "rsa:3072", "-sha256",
                "-days", "3650", "-nodes", "-keyout", str(ca_key),
                "-out", str(ca_cert), "-subj", "/CN=Hotel POS Local CA",
                "-addext", "basicConstraints=critical,CA:TRUE",
                "-addext", "keyUsage=critical,keyCertSign,cRLSign",
            ],
            check=True,
        )
        subprocess.run(
            [
                openssl, "req", "-newkey", "rsa:2048", "-nodes",
                "-keyout", str(server_key), "-out", str(request),
                "-subj", f"/CN={ip_address}",
            ],
            check=True,
        )
        subprocess.run(
            [
                openssl, "x509", "-req", "-in", str(request),
                "-CA", str(ca_cert), "-CAkey", str(ca_key),
                "-CAcreateserial", "-out", str(server_cert),
                "-days", "825", "-sha256", "-extfile", str(extensions),
            ],
            check=True,
        )
    except (OSError, subprocess.CalledProcessError) as exc:
        for path in files:
            path.unlink(missing_ok=True)
        raise SystemExit(f"Certificate generation failed: {exc}") from exc
    finally:
        request.unlink(missing_ok=True)
        serial.unlink(missing_ok=True)
        extensions.unlink(missing_ok=True)

    print(f"HTTPS certificate created for {ip_address}.")
    print(f"Install this public CA certificate on Android: {ca_cert}")
    print(f"Keep the private CA key secret and out of Git: {ca_key}")


if __name__ == "__main__":
    main()
