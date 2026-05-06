from urllib.parse import urlparse

from flask import Flask, render_template, request


SIGNAL_GROUPS = [
    {
        "title": "Registry",
        "items": ["Ownership", "Creation date", "Expiration"],
    },
    {
        "title": "Network",
        "items": ["DNS", "Nameservers", "Mail records"],
    },
    {
        "title": "Security",
        "items": ["TLS", "Certificate chain", "Headers"],
    },
]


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


def create_app() -> Flask:
    app = Flask(__name__)

    @app.route("/", methods=["GET", "POST"])
    def index() -> str:
        domain = ""
        error = None
        submitted = request.method == "POST"

        if submitted:
            domain = request.form.get("domain", "")
            normalized_domain = normalize_domain(domain)

            if normalized_domain is None:
                error = "Enter a valid domain, like example.com."
            else:
                domain = normalized_domain

        return render_template(
            "index.html",
            domain=domain,
            error=error,
            submitted=submitted,
            signal_groups=SIGNAL_GROUPS,
        )

    return app


def main() -> None:
    create_app().run(debug=True)
