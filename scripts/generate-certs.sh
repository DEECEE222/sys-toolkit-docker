#!/bin/bash
# ──────────────────────────────────────────────────────────────────────────────
# generate-certs.sh – Genera certificados TLS autofirmados para desarrollo local
#
# Uso: bash scripts/generate-certs.sh
# Requiere: openssl
# ──────────────────────────────────────────────────────────────────────────────

set -euo pipefail

CERTS_DIR="$(dirname "$0")/../nginx/certs"
mkdir -p "$CERTS_DIR"

echo "▶ Generando clave privada RSA 4096 bits..."
openssl genrsa -out "$CERTS_DIR/selfsigned.key" 4096

echo "▶ Generando certificado autofirmado (válido 365 días)..."
openssl req -new -x509 \
    -key "$CERTS_DIR/selfsigned.key" \
    -out "$CERTS_DIR/selfsigned.crt" \
    -days 365 \
    -subj "/C=ES/ST=Madrid/L=Madrid/O=Fase8DevOps/CN=localhost"

echo "✓ Certificados generados en: $CERTS_DIR"
ls -lh "$CERTS_DIR"
