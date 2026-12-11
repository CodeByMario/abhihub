from urllib.parse import parse_qs, urlparse
from unittest.mock import patch

from app import app


def _admin_client():
    client = app.test_client()
    with client.session_transaction() as session:
        session['user'] = {
            'uid': 'admin-user',
            'email': 'admin@example.test',
            'role': 'admin',
        }
    return client


def test_admin_pdf_preview_uses_pdfjs_instead_of_resource_page():
    document = {
        'title': 'Algorithms',
        'file_type': 'pdf',
        'file_url': 'https://storage.example.test/algorithms.pdf',
    }

    with patch(
        'methods.supabase_helper.get_document_by_id_rich',
        return_value={'success': True, 'data': document},
    ), patch('routes.api.generate_pdf_token', return_value='short-lived-token'):
        response = _admin_client().get('/admin/files/doc-123/preview')

    assert response.status_code == 302
    location = urlparse(response.headers['Location'])
    assert location.path.endswith('/pdfjs-6.1.200-dist/web/viewer.html')
    query = parse_qs(location.query)
    assert query['download'] == ['false']
    assert query['file'][0] == (
        '/api/view-doc/doc-123/stream?token=short-lived-token&stream=1'
    )


def test_admin_image_preview_renders_only_the_image():
    document = {
        'title': 'Diagram',
        'file_type': 'image/png',
        'file_url': 'https://storage.example.test/diagram.png',
    }

    with patch(
        'methods.supabase_helper.get_document_by_id_rich',
        return_value={'success': True, 'data': document},
    ), patch('routes.api.generate_pdf_token', return_value='short-lived-token'):
        response = _admin_client().get('/admin/files/doc-123/preview')

    assert response.status_code == 200
    assert b'<img' in response.data
    assert b'Inline preview is not available' not in response.data


def test_non_admin_cannot_open_admin_file_preview():
    client = app.test_client()
    with client.session_transaction() as session:
        session['user'] = {
            'uid': 'student-user',
            'email': 'student@example.test',
            'role': 'student',
        }

    response = client.get('/admin/files/doc-123/preview')

    assert response.status_code == 403
