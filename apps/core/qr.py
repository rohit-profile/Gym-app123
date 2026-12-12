import io

import qrcode
from django.http import HttpResponse


def qr_image(data, box=10):
    code = qrcode.QRCode(error_correction=qrcode.constants.ERROR_CORRECT_M, box_size=box, border=3)
    code.add_data(data)
    code.make(fit=True)
    return code.make_image(fill_color="black", back_color="white").convert("RGB")


def qr_response(data, filename, download=False):
    out = io.BytesIO()
    qr_image(data).save(out, "PNG")
    response = HttpResponse(out.getvalue(), content_type="image/png")
    disposition = "attachment" if download else "inline"
    response["Content-Disposition"] = f'{disposition}; filename="{filename}"'
    response["Cache-Control"] = "private, no-store"
    return response
