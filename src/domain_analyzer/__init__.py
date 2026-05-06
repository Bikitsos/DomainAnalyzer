import socket
import ssl
from datetime import datetime, timezone
from urllib.error import HTTPError, URLError
from urllib.parse import urlparse
from urllib.request import Request, urlopen

import dns.exception
import dns.resolver
from flask import Flask, render_template, request


SIGNAL_GROUPS = [
    {
        "title": "DNS",
        "items": ["A", "AAAA", "MX", "NS"],
    },
    {
        "title": "Web",
        "items": ["HTTP", "HTTPS", "Redirects"],
    },
    {
        "title": "TLS",
        "items": ["Issuer", "Expiry", "Subject"],
    },
]

DNS_RECORD_TYPES = ["A", "AAAA", "MX", "NS", "TXT"]


def normalize_domain(value: str) -> str | None:
    candidate = value.strip().lower()
    if not candidate:
        return None

    parsed = urlparse(candidate if "://" in candidate else f"//{candidate}")
    hostname = parsed.hostname or ""
    domain = hostname.removeprefix("www.").rstrip(".")
    labels = domain.split(".")

    if len(labels) < 2:
        return None

    if any(not label or label.startswith("-") or label.endswith("-") for label in labels):
        return None

    if any(not all(character.isalnum() or character == "-" for character in label) for label in labels):
        return None

    return domain


def lookup_dns_records(domain: str) -> list[dict[str, object]]:
    resolver = dns.resolver.Resolver()
    resolver.timeout = 2
    resolver.lifetime = 4
    records = []

    for record_type in DNS_RECORD_TYPES:
        try:
            answers = resolver.resolve(domain, record_type)
            values = [answer.to_text().strip('"') for answer in answers]
            status = "Found"
        except dns.resolver.NoAnswer:
            values = []
            status = "No record"
        except dns.resolver.NXDOMAIN:
            values = []
            status = "Domain not found"
        except dns.exception.DNSException as exc:
            values = []
            status = f"Lookup failed: {exc.__class__.__name__}"

        records.append(
            {
                "type": record_type,
                "status": status,
                "values": values[:5],
                "extra_count": max(len(values) - 5, 0),
            }
        )

    return records


def check_web_endpoint(domain: str, scheme: str) -> dict[str, object]:
    url = f"{scheme}://{domain}"
    request_headers = {"User-Agent": "DomainAnalyzer/0.1"}

    try:
        request = Request(url, headers=request_headers, method="HEAD")
        with urlopen(request, timeout=5) as response:
            return {
                "scheme": scheme.upper(),
                "ok": True,
                "status": response.status,
                "final_url": response.url,
                "server": response.headers.get("Server", "Unknown"),
            }
    except HTTPError as exc:
        return {
            "scheme": scheme.upper(),
            "ok": exc.code < 500,
            "status": exc.code,
            "final_url": exc.url,
            "server": exc.headers.get("Server", "Unknown") if exc.headers else "Unknown",
        }
    except (URLError, TimeoutError, ValueError) as exc:
        return {
            "scheme": scheme.upper(),
            "ok": False,
            "status": None,
            "final_url": url,
            "server": "Unknown",
            "error": getattr(exc, "reason", str(exc)),
        }


def inspect_tls_certificate(domain: str) -> dict[str, object]:
    context = ssl.create_default_context()

    try:
        with socket.create_connection((domain, 443), timeout=5) as tcp_socket:
            with context.wrap_socket(tcp_socket, server_hostname=domain) as tls_socket:
                certificate = tls_socket.getpeercert()
    except (OSError, ssl.SSLError) as exc:
        return {"ok": False, "error": str(exc)}

    subject = _certificate_name(certificate.get("subject", []))
    issuer = _certificate_name(certificate.get("issuer", []))
    expires_at_raw = certificate.get("notAfter", "")
    expires_at = _parse_certificate_date(expires_at_raw)

    days_remaining = None
    if expires_at is not None:
        days_remaining = (expires_at - datetime.now(timezone.utc)).days

    return {
        "ok": True,
        "subject": subject or domain,
        "issuer": issuer or "Unknown",
        "expires_at": expires_at.strftime("%Y-%m-%d") if expires_at else expires_at_raw,
        "days_remaining": days_remaining,
    }


def analyze_domain(domain: str) -> dict[str, object]:
    return {
        "dns_records": lookup_dns_records(domain),
        "web_checks": [
            check_web_endpoint(domain, "https"),
            check_web_endpoint(domain, "http"),
        ],
        "tls": inspect_tls_certificate(domain),
    }


def _certificate_name(parts: tuple[tuple[tuple[str, str], ...], ...] | list[object]) -> str | None:
    for section in parts:
        for key, value in section:
            if key == "commonName":
                return value
    return None


def _parse_certificate_date(value: str) -> datetime | None:
    if not value:
        return None

    try:
        return datetime.strptime(value, "%b %d %H:%M:%S %Y %Z").replace(tzinfo=timezone.utc)
    except ValueError:
        return None


def create_app() -> Flask:
    app = Flask(__name__)

    @app.route("/", methods=["GET", "POST"])
    def index() -> str:
        domain = ""
        error = None
        analysis = None
        submitted = request.method == "POST"

        if submitted:
            domain = request.form.get("domain", "")
            normalized_domain = normalize_domain(domain)

            if normalized_domain is None:
                error = "Enter a valid domain, like example.com."
            else:
                domain = normalized_domain
                analysis = analyze_domain(domain)

        return render_template(
            "index.html",
            domain=domain,
            error=error,
            analysis=analysis,
            submitted=submitted,
            signal_groups=SIGNAL_GROUPS,
        )

    return app


def main() -> None:
    create_app().run(debug=True)
