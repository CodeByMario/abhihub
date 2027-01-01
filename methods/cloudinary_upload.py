"""
Cloudinary Upload Helper
Provides functions to upload files to Cloudinary with compression and optimization.
"""

import os
import io
import time
import cloudinary
import cloudinary.uploader
from PIL import Image
try:
    from pypdf import PdfReader, PdfWriter
except ImportError:
    PdfReader = PdfWriter = None
from typing import Dict, Optional, BinaryIO
from dotenv import load_dotenv
import logging

# Load environment variables
load_dotenv()

# Configure Cloudinary
cloudinary.config(
    cloud_name=os.getenv("CLOUDINARY_CLOUD_NAME"),
    api_key=os.getenv("CLOUDINARY_API_KEY"),
    api_secret=os.getenv("CLOUDINARY_API_SECRET"),
    secure=True
)

# File type to resource type mapping
def get_cloudinary_resource_type(filename: str) -> str:
    """
    Determine Cloudinary resource type based on file extension.

    Args:
        filename: Original filename

    Returns:
        'image', 'video', or 'raw'
    """
    ext = filename.rsplit('.', 1)[-1].lower() if '.' in filename else ''

    image_extensions = {'png', 'jpg', 'jpeg', 'gif', 'webp', 'svg', 'bmp', 'tiff'}
    video_extensions = {'mp4', 'mov', 'avi', 'wmv', 'flv', 'webm'}

    if ext in image_extensions:
        return 'image'
    elif ext in video_extensions:
        return 'video'
    else:
        return 'raw'  # For PDFs, docs, archives, etc.

def _get_upload_control_settings() -> Dict:
    """Read admin upload/watermark settings with safe defaults."""
    try:
        from services.admin_service import get_site_settings
        return get_site_settings() or {}
    except Exception:
        return {}


def _compute_watermark_pos(w: int, h: int, wm_w: int, wm_h: int, pad: int, location: str):
    """Compute top-left (x, y) for PIL image/text watermark placement."""
    loc = (location or 'bottom-right').lower()
    if loc == 'bottom-left':
        return pad, h - wm_h - pad
    if loc == 'top-right':
        return w - wm_w - pad, pad
    if loc == 'top-left':
        return pad, pad
    if loc == 'center':
        return (w - wm_w) // 2, (h - wm_h) // 2
    return w - wm_w - pad, h - wm_h - pad


def _build_pdf_logo_stamp(opacity: float = 0.40):
    """Build a lightweight 1-page PDF stamp from the AbhiHub logo for watermarking."""
    for rel in (('static', 'images', 'logo.png'), ('static', 'premium', 'images', 'logo.png')):
        logo_path = os.path.join(os.getcwd(), *rel)
        if os.path.isfile(logo_path):
            logo = Image.open(logo_path).convert('RGBA')
            logo.thumbnail((96, 96), Image.Resampling.LANCZOS)
            bg = Image.new('RGB', logo.size, (255, 255, 255))
            alpha = logo.split()[3].point(lambda p: int(p * float(opacity)))
            bg.paste(logo.convert('RGB'), mask=alpha)
            buf = io.BytesIO()
            bg.save(buf, format='PDF')
            return PdfReader(io.BytesIO(buf.getvalue())).pages[0]
    return None


def compress_pdf(file_data: bytes, add_watermark: bool = None) -> bytes:
    """
    Strip metadata and compress PDF content streams using pypdf.
    Stamps AbhiHub logo only when enabled via admin settings (disabled by default) or add_watermark=True.
    """
    try:
        from pypdf import Transformation
        settings = _get_upload_control_settings()
        if add_watermark is None:
            add_watermark = bool(settings.get('upload_pdf_watermark_enabled', False)) and settings.get('upload_watermark_type', 'logo') != 'none'
        wm_loc = (settings.get('upload_watermark_location') or 'bottom-right').lower()
        wm_opacity = float(settings.get('upload_watermark_opacity', 0.40) or 0.40)

        reader = PdfReader(io.BytesIO(file_data))
        writer = PdfWriter()
        stamp_page = _build_pdf_logo_stamp(opacity=wm_opacity) if add_watermark else None
        for src_page in reader.pages:
            page = writer.add_page(src_page)
            if stamp_page is not None:
                try:
                    pw = float(page.mediabox.width)
                    ph = float(page.mediabox.height)
                    sw = float(stamp_page.mediabox.width)
                    sh = float(stamp_page.mediabox.height)
                    if pw > 0 and ph > 0 and sw > 0:
                        target_w = pw * 0.10
                        scale = target_w / sw
                        target_h = sh * scale
                        if wm_loc == 'bottom-left':
                            tx, ty = pw * 0.02, ph * 0.02
                        elif wm_loc == 'top-right':
                            tx, ty = pw - target_w - (pw * 0.02), ph - target_h - (ph * 0.02)
                        elif wm_loc == 'top-left':
                            tx, ty = pw * 0.02, ph - target_h - (ph * 0.02)
                        elif wm_loc == 'center':
                            tx, ty = (pw - target_w) / 2.0, (ph - target_h) / 2.0
                        else:
                            tx, ty = pw - target_w - (pw * 0.02), ph * 0.02
                        page.merge_transformed_page(
                            stamp_page,
                            Transformation().scale(scale, scale).translate(tx, ty),
                        )
                except Exception:
                    pass
            try:
                page.compress_content_streams()
            except Exception:
                pass
        writer.add_metadata({})
        out = io.BytesIO()
        writer.write(out)
        cleaned = out.getvalue()
        if stamp_page is not None or len(cleaned) < len(file_data):
            logging.info(f"✓ PDF watermarked & compressed → {len(cleaned)} bytes (was {len(file_data)})")
            return cleaned
        logging.info(f"✓ PDF compression produced no size reduction; keeping original ({len(file_data)} bytes)")
        return file_data
    except Exception as e:
        logging.warning("PDF compression/watermark failed, keeping original (error_type=%s)", type(e).__name__)
        return file_data

def compress_image(file_data: bytes, format: str = 'JPEG', quality: int = 75) -> bytes:
    """
    Compress image, convert document photos to high-contrast grayscale,
    strip EXIF metadata, and maximize legibility of text documents.
    """
    try:
        img = Image.open(io.BytesIO(file_data))

        # Auto-rotate based on EXIF orientation before stripping
        try:
            from PIL import ImageOps
            img = ImageOps.exif_transpose(img)
        except Exception:
            pass

        settings = _get_upload_control_settings()
        img_filter = (settings.get('upload_image_filter') or 'gray').lower()

        if img_filter != 'original':
            from PIL import ImageEnhance, ImageOps
            if img_filter == 'color':
                img = ImageOps.autocontrast(img.convert('RGB'), cutoff=1)
                img = ImageEnhance.Contrast(img).enhance(1.10)
            else:
                img = img.convert('L')
                img = ImageOps.autocontrast(img, cutoff=1)
                img = ImageEnhance.Contrast(img).enhance(1.15)
                if img_filter == 'bw':
                    img = img.point(lambda x: 255 if x > 140 else 0, '1')

        # Ensure RGB mode for watermarking and consistent saving
        if img.mode != 'RGB':
            img = img.convert('RGB')

        # Add watermark when enabled by admin settings
        wm_enabled = settings.get('upload_image_watermark_enabled', True) is not False
        wm_type = (settings.get('upload_watermark_type') or 'logo').lower()
        wm_text = (settings.get('upload_watermark_text') or 'AbhiHub').strip() or 'AbhiHub'
        wm_loc = (settings.get('upload_watermark_location') or 'bottom-right').lower()
        wm_opacity = float(settings.get('upload_watermark_opacity', 0.45) or 0.45)

        if wm_enabled and wm_type != 'none':
            try:
                w, h = img.size
                pad = max(12, int(min(w, h) * 0.02))
                wm_img_path = os.path.join(os.getcwd(), 'static', 'images', 'logo.png')
                if not os.path.isfile(wm_img_path):
                    wm_img_path = os.path.join(os.getcwd(), 'static', 'premium', 'images', 'logo.png')

                if wm_type == 'logo' and os.path.isfile(wm_img_path):
                    wm = Image.open(wm_img_path).convert('RGBA')
                    target_wm_w = max(28, int(w * 0.12))
                    target_wm_h = int(wm.height * (target_wm_w / wm.width))
                    wm = wm.resize((target_wm_w, target_wm_h), Image.Resampling.LANCZOS)
                    alpha = wm.split()[3].point(lambda p: int(p * wm_opacity))
                    wm.putalpha(alpha)
                    wx, wy = _compute_watermark_pos(w, h, target_wm_w, target_wm_h, pad, wm_loc)
                    img.paste(wm, (wx, wy), wm)
                else:
                    from PIL import ImageDraw, ImageFont
                    draw = ImageDraw.Draw(img)
                    font_size = max(16, int(w * 0.025))
                    try:
                        font = ImageFont.truetype("arial.ttf", font_size)
                    except Exception:
                        font = ImageFont.load_default()
                    bbox = draw.textbbox((0, 0), wm_text, font=font) if hasattr(draw, 'textbbox') else (0, 0, font_size * 4, font_size)
                    tw, th = bbox[2] - bbox[0], bbox[3] - bbox[1]
                    wx, wy = _compute_watermark_pos(w, h, tw, th, pad, wm_loc)
                    draw.text((wx + 1, wy + 1), wm_text, fill=(0, 0, 0), font=font)
                    draw.text((wx, wy), wm_text, fill=(255, 255, 255), font=font)
            except Exception as wm_err:
                logging.warning("Watermark operation failed (error_type=%s)", type(wm_err).__name__)

        output = io.BytesIO()
        save_kwargs = {'format': format, 'optimize': True}
        if format.upper() in ('JPEG', 'WEBP'):
            save_kwargs['quality'] = quality

        img.save(output, **save_kwargs)
        compressed = output.getvalue()
        logging.info(f"✓ Document image converted to grayscale & compressed to {len(compressed)} bytes")
        return compressed
    except Exception as e:
        logging.error("Image compression failed (error_type=%s)", type(e).__name__)
        # Strip EXIF metadata to protect user location/device privacy on fallback
        try:
            with Image.open(io.BytesIO(file_data)) as fallback_img:
                clean_buf = io.BytesIO()
                fallback_img.save(clean_buf, format=fallback_img.format or 'JPEG')
                return clean_buf.getvalue()
        except Exception:
            return file_data

def sanitize_filename(filename: str) -> str:
    """
    Sanitize filename for safe cloud storage.

    Args:
        filename: Original filename

    Returns:
        Sanitized filename
    """
    # Remove path components and dangerous characters
    import re
    filename = os.path.basename(filename)
    filename = re.sub(r'[^\w\s.-]', '_', filename)
    filename = re.sub(r'\s+', '_', filename)
    filename = filename.lower()
    return filename

def upload_file_to_cloudinary(
    file_data: BinaryIO,
    filename: str,
    user_id: str,
    folder: str = "uploads",
    compress: bool = True
) -> Dict:
    """
    Upload file to Cloudinary with compression and user ID tracking.

    Args:
        file_data: File data (file object or bytes)
        filename: Original filename
        user_id: User ID for tracking and naming
        folder: Cloudinary folder path
        compress: Whether to compress images (default: True)

    Returns:
        dict: {
            'success': bool,
            'url': str,
            'secure_url': str,
            'public_id': str,
            'resource_type': str,
            'format': str,
            'bytes': int,
            'original_filename': str,
            'error': str (if failed),
            'supabase_url': str (optional, fallback URL)
        }
    """
    try:
        # Read file data if it's a file object
        if hasattr(file_data, 'read'):
            file_bytes = file_data.read()
            file_data.seek(0)  # Reset for potential reuse
        else:
            file_bytes = file_data

        # Determine resource type
        resource_type = get_cloudinary_resource_type(filename)
        ext = filename.rsplit('.', 1)[-1].lower() if '.' in filename else ''

        original_bytes = len(file_bytes)
        compression_applied = False

        # Compress / clean files if enabled by caller and admin settings
        settings = _get_upload_control_settings()
        if compress and settings.get('upload_compression_enabled', True) is not False:
            if resource_type == 'image':
                format_map = {
                    'jpg': 'JPEG', 'jpeg': 'JPEG',
                    'png': 'PNG', 'webp': 'WEBP'
                }
                image_format = format_map.get(ext, 'JPEG')
                file_bytes = compress_image(file_bytes, format=image_format, quality=85)
                logging.info(f"✓ Image compressed: {len(file_bytes)} bytes")
                compression_applied = len(file_bytes) < original_bytes
            elif ext == 'pdf':
                compressed_bytes = compress_pdf(file_bytes)
                compression_applied = len(compressed_bytes) < original_bytes
                file_bytes = compressed_bytes
                logging.info(f"✓ PDF metadata stripped: {len(file_bytes)} bytes")

        # Create unique filename with user ID and timestamp
        timestamp = int(time.time())
        sanitized_name = sanitize_filename(filename)
        name_without_ext = sanitized_name.rsplit('.', 1)[0] if '.' in sanitized_name else sanitized_name
        ext = sanitized_name.rsplit('.', 1)[-1] if '.' in sanitized_name else ''

        public_id = f"{user_id}_{timestamp}_{name_without_ext}"
        # Cloudinary Free tier blocks PDF sharing/delivery.
        # Keep the file bytes intact, but upload with a non-PDF extension
        # so Cloudinary does not apply PDF-specific delivery restrictions.
        # The app still serves it with Content-Type: application/pdf.
        is_pdf = (ext and ext.lower() == 'pdf') or (resource_type == 'raw' and filename.lower().endswith('.pdf'))
        if is_pdf:
            public_id = f"{public_id}.txt"
            resource_type = 'raw'
        elif resource_type == 'raw' and ext:
            public_id = f"{public_id}.{ext}"

        # Upload to Cloudinary
        upload_params = {
            'public_id': public_id,
            'resource_type': resource_type,
            'type': 'authenticated',
            'folder': folder,
            'overwrite': False,
            'use_filename': False,
            'unique_filename': False,
        }

        # Add optimization for different resource types
        if resource_type == 'image':
            upload_params['quality'] = 'auto:good'
            upload_params['fetch_format'] = 'auto'
        elif resource_type == 'raw':
            # For PDFs and documents
            upload_params['resource_type'] = 'raw'
        logging.info(f"📤 Uploading to Cloudinary: {public_id}")
        if is_pdf and not public_id.lower().endswith('.txt'):
            raise ValueError("PDF Cloudinary public ID must use a .txt suffix")
        result = cloudinary.uploader.upload(file_bytes, **upload_params)

        def _bg_register_storage_asset(res_data, orig_filename):
            try:
                from methods.supabase_helper import init_supabase
                client = init_supabase()
                if client:
                    client.table('storage_assets').upsert({
                        'provider': 'cloudinary',
                        'provider_public_id': res_data.get('public_id'),
                        'filename': orig_filename or res_data.get('original_filename') or res_data.get('public_id'),
                        'public_url': res_data.get('secure_url') or res_data.get('url'),
                        'mime': res_data.get('format', 'unknown'),
                        'status': 'PENDING'
                    }, on_conflict='provider,provider_public_id', ignore_duplicates=True).execute()
            except Exception as _e:
                logging.debug(f"[cloudinary] Storage asset registration skipped: {_e}")

        import threading
        threading.Thread(
            target=_bg_register_storage_asset,
            args=(result, filename),
            daemon=True
        ).start()

        logging.info("✅ Upload successful")

        return {
            'success': True,
            'url': result.get('url'),
            'secure_url': result.get('secure_url'),
            'public_id': result.get('public_id'),
            'resource_type': result.get('resource_type'),
            'format': result.get('format'),
            'bytes': result.get('bytes'),
            'original_filename': filename,
            'cloudinary_filename': f"{public_id.rsplit('/', 1)[-1]}",
            'source_extension': ext,
            'uploaded_extension': 'txt' if is_pdf else ext,
            'pdf_uploaded_as_txt': is_pdf,
            'original_bytes': original_bytes,
            'processed_bytes': len(file_bytes),
            'compression_requested': bool(compress),
            'compression_applied': compression_applied,
            'width': result.get('width'),
            'height': result.get('height'),
            # Optional fallback fields
            'supabase_url': result.get('supabase_url'),
            'supabase_public_id': result.get('supabase_public_id')
        }
    except Exception as e:
        logging.error("Cloudinary upload failed (error_type=%s)", type(e).__name__)
        return {
            'success': False,
            'error': str(e),
            'original_filename': filename
        }

def delete_file_from_cloudinary(public_id: str, resource_type: str = 'raw') -> Dict:
    """
    Delete a file from Cloudinary.

    Args:
        public_id: Cloudinary public ID
        resource_type: Resource type ('image', 'video', or 'raw')

    Returns:
        dict: {'success': bool, 'result': str}
    """
    try:
        result = cloudinary.uploader.destroy(
            public_id, resource_type=resource_type, type='authenticated'
        )
        if result.get('result') != 'ok':
            # Older assets were uploaded with Cloudinary's default public type.
            result = cloudinary.uploader.destroy(
                public_id, resource_type=resource_type, type='upload'
            )
        return {
            'success': result.get('result') == 'ok',
            'result': result.get('result')
        }
    except Exception as e:
        logging.error("Cloudinary delete failed (error_type=%s)", type(e).__name__)
        return {
            'success': False,
            'error': str(e)
        }
