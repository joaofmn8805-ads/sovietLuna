"""Gerador oficial de código PIX (BR Code EMVCo/BCB) e QR Code em Base64."""

import base64
import io
import re
import unicodedata
import qrcode


def _sanitizar_texto(texto: str, max_len: int) -> str:
    """Remove acentos e caracteres inválidos para campos do padrão EMVCo."""
    normalizado = unicodedata.normalize("NFKD", texto or "")
    ascii_only = normalizado.encode("ascii", "ignore").decode("ascii")
    limpo = re.sub(r"[^A-Za-z0-9 \-]", "", ascii_only).strip().upper()
    return limpo[:max_len] or "SOVIETLUNA"


def _tlv(tag: str, valor: str) -> str:
    """Monta um campo TLV (Tag-Length-Value) com tamanho em 2 dígitos."""
    return f"{tag}{len(valor):02d}{valor}"


def _crc16_ccitt(payload: str) -> str:
    """Calcula o checksum CRC16-CCITT (polinômio 0x1021, inicial 0xFFFF)."""
    crc = 0xFFFF
    for byte in payload.encode("utf-8"):
        crc ^= byte << 8
        for _ in range(8):
            if crc & 0x8000:
                crc = ((crc << 1) ^ 0x1021) & 0xFFFF
            else:
                crc = (crc << 1) & 0xFFFF
    return f"{crc:04X}"


def gerar_payload_pix(
    chave_pix: str,
    nome_recebedor: str,
    cidade: str,
    valor: float,
    txid: str = "SOVIETLUNA",
) -> str:
    """Gera a string PIX Copia e Cola compatível com todos os bancos brasileiros."""
    chave = chave_pix.strip()
    nome = _sanitizar_texto(nome_recebedor, 25)
    cidade_limpa = _sanitizar_texto(cidade, 15)
    txid_limpo = re.sub(r"[^A-Za-z0-9]", "", txid or "SOVIETLUNA")[:25] or "SOVIETLUNA"

    merchant_account = _tlv("00", "br.gov.bcb.pix") + _tlv("01", chave)
    additional_data = _tlv("05", txid_limpo)

    partes = [
        _tlv("00", "01"),
        _tlv("26", merchant_account),
        _tlv("52", "0000"),
        _tlv("53", "986"),
        _tlv("54", f"{valor:.2f}"),
        _tlv("58", "BR"),
        _tlv("59", nome),
        _tlv("60", cidade_limpa),
        _tlv("62", additional_data),
        "6304",
    ]
    base_payload = "".join(partes)
    return base_payload + _crc16_ccitt(base_payload)


def gerar_qrcode_base64(payload: str) -> str:
    """Gera um QR Code PNG em Base64 (data URI) a partir do payload PIX."""
    qr = qrcode.QRCode(
        version=None,
        error_correction=qrcode.constants.ERROR_CORRECT_M,
        box_size=8,
        border=2,
    )
    qr.add_data(payload)
    qr.make(fit=True)
    img = qr.make_image(fill_color="#111111", back_color="#FFFFFF")

    buffer = io.BytesIO()
    img.save(buffer, format="PNG")
    b64 = base64.b64encode(buffer.getvalue()).decode("ascii")
    return f"data:image/png;base64,{b64}"
