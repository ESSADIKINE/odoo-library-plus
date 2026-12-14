from unittest.mock import MagicMock, patch

from odoo.exceptions import UserError, ValidationError
from odoo.tests import tagged
from odoo.tests.common import TransactionCase
from odoo.tools import mute_logger

from odoo.addons.library_plus.models.isbn import is_valid_isbn, isbn10_to_isbn13, normalize_isbn

# 0-306-40615-2 / 978-0-306-40615-7 is the worked example of the ISBN standard.
ISBN10 = "0-306-40615-2"
ISBN13 = "978-0-306-40615-7"


@tagged("post_install", "-at_install")
class TestIsbnHelpers(TransactionCase):
    def test_validation(self):
        self.assertTrue(is_valid_isbn(ISBN10))
        self.assertTrue(is_valid_isbn(ISBN13))
        self.assertTrue(is_valid_isbn("0-8044-2957-X"))
        self.assertFalse(is_valid_isbn("978-0-306-40615-8"))
        self.assertFalse(is_valid_isbn("12345"))
        self.assertFalse(is_valid_isbn("abcdefghij"))

    def test_normalize_and_convert(self):
        self.assertEqual(normalize_isbn(" 0-8044-2957-x "), "080442957X")
        self.assertEqual(isbn10_to_isbn13("0306406152"), "9780306406157")


@tagged("post_install", "-at_install")
class TestBookIsbn(TransactionCase):
    def test_isbn_normalized_and_checked(self):
        book = self.env["library.book"].create({"name": "Standard", "isbn": ISBN13})
        self.assertEqual(book.isbn, "9780306406157")
        with self.assertRaises(ValidationError):
            self.env["library.book"].create({"name": "Wrong", "isbn": "9780306406158"})

    def test_isbn_unique(self):
        self.env["library.book"].create({"name": "First", "isbn": ISBN13})
        with mute_logger("odoo.sql_db"), self.assertRaises(Exception):
            with self.env.cr.savepoint():
                self.env["library.book"].create({"name": "Second", "isbn": "9780306406157"})

    def _response(self, status=200, payload=None, content=b"", content_type="application/json"):
        response = MagicMock()
        response.status_code = status
        response.json.return_value = payload or {}
        response.content = content
        response.headers = {"Content-Type": content_type}
        response.raise_for_status.return_value = None
        return response

    def test_fetch_from_open_library(self):
        book = self.env["library.book"].create({"name": "/", "isbn": ISBN13})
        responses = {
            "https://openlibrary.org/isbn/9780306406157.json": self._response(
                payload={
                    "title": "Fetched title",
                    "publishers": ["Test Press"],
                    "publish_date": "March 1999",
                    "number_of_pages": 321,
                    "authors": [{"key": "/authors/OL1A"}],
                }
            ),
            "https://openlibrary.org/authors/OL1A.json": self._response(payload={"name": "Ada Author"}),
        }

        def fake_get(url, timeout=None):
            if "covers.openlibrary.org" in url:
                return self._response(status=404, content_type="text/html")
            return responses[url]

        with patch("odoo.addons.library_plus.models.library_book.requests.get", side_effect=fake_get):
            book.action_fetch_from_isbn()

        self.assertEqual(book.name, "Fetched title")
        self.assertEqual(book.publisher, "Test Press")
        self.assertEqual(book.publication_year, 1999)
        self.assertEqual(book.pages, 321)
        self.assertEqual(book.author_ids.name, "Ada Author")
        self.assertEqual(book.author_ids.openlibrary_key, "/authors/OL1A")

    def test_fetch_unknown_isbn(self):
        book = self.env["library.book"].create({"name": "Unknown", "isbn": ISBN10})
        with patch(
            "odoo.addons.library_plus.models.library_book.requests.get",
            return_value=self._response(status=404),
        ), self.assertRaises(UserError):
            book.action_fetch_from_isbn()
