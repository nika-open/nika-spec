#!/usr/bin/env python3
# SPDX-License-Identifier: Apache-2.0
"""nika:url argument refusals, their codes, and the deferred-expression negative controls."""

import unittest

from url_core import ARG_CODE, NAME_CODE, URL_CODE, findings, name_reason, url_reason


def codes(args):
    return [code for code, _detail in findings(args)]


class UrlTests(unittest.TestCase):
    def test_addresses_the_whatwg_parser_reads(self):
        for url in ["https://example.com", "https:example.com", "HTTPS://EXAMPLE.COM",
                    "https:\\\\example.com", "  https://example.com  ", "https://example.com:/",
                    "https://example.com:0443/", "https://example.com:65535/",
                    "https://Shop.Example.com:8443/a/b/?q=1#frag", "https://exаmple.com/login",
                    "https://xn--exmple-4nf.com/", "https://XN--EXMPLE-4NF.COM/",
                    "http://3232235777/admin", "http://0300.0250.0x1.01/", "http://127.0.0.1./",
                    "http://0x/", "http://[2001:DB8:0:0:0:0:0:1]:8080/", "https://[::ffff:1.2.3.4]/",
                    "https://co.uk/", "https://bit.ly/3xYz", "https://./", "https://example..com/",
                    "https://user:secret@ex%61mple.com.:443/a//b/", "https://%31%32%37.0.0.1/",
                    "https://example。com/", "wss://example.com/x", "ws://example.com",
                    "ftp://example.com", "https://ab--cd.com", "https://-example-.com",
                    "https://exa_mple.com", "https://@example.com/", "https://example.com/@x",
                    "https://example.com/" + "a" * 8000,
                    # any scheme the parser reads: no host, an opaque host, the empty host
                    "mailto:someone@example.com?subject=hi", "tel:+15555550123",
                    "sms:+15555550123?body=hi", "market://details?id=com.example.app",
                    "itms-apps://apps.apple.com/app/id123",
                    "intent://scan/#Intent;scheme=example;package=com.example.reader;end",
                    "javascript:alert(1)", "data:text/plain,x", "urn:isbn:123", "foo://bar",
                    "foo:///x", "foo:/a/b", "foo://[::1]:8080/x", "foo://h%ZZ/",
                    "file:///etc/hosts", "file://server.example.com/share/doc.txt",
                    "file://localhost/x", "file:etc", "file://C:/x"]:
            with self.subTest(url=url):
                self.assertIsNone(url_reason(url))
                self.assertEqual(codes({"url": url}), [])

    def test_addresses_that_fail(self):
        for url in [42, None, True, ["https://example.com"], {"href": "https://example.com"},
                    "", "not a url", "://example.com", "example.com", "1abc:x",
                    "https://", "https:///", "https://:80/", "https://user@/",
                    "foo://exa mple/", "foo://exa\\mple/", "foo://:80/", "foo://user@/x",
                    "foo://[::1/", "foo://h:99999/", "foo://^/", "file://user@host/x",
                    "file://host:80/x", "file://exa mple/x", "file://[::1/x",
                    "https://exa mple.com/", "https://exa<mple.com", "https://exa^mple.com",
                    "https://exa|mple.com", "https://ex%2Fmple.com", "https://ex%25mple.com",
                    "https://ex%00mple.com", "https://%FF.com", "https://example.com:65536/",
                    "https://example.com:99999/", "https://example.com:-1/", "https://example.com:80a/",
                    "http://256.256.256.256/", "http://1.2.3.4.5/", "http://4294967296/",
                    "http://09/", "http://1.2.3.09/", "https://example.123/", "https://example.0x1/",
                    "https://[::1", "https://[::1]x/", "https://[fe80::1%25eth0]/",
                    "https://[1:2:3:4:5:6:7:8:9]/", "https://[g::1]/", "https://xn--a.com/",
                    "https://xn--zz.com/", "https://example.com/" + "a" * 8200]:
            with self.subTest(url=url):
                self.assertTrue(url_reason(url))
                self.assertEqual(codes({"url": url}), [URL_CODE])

    def test_a_diagnostic_never_quotes_the_userinfo(self):
        for url in ["https://user:s3cret@exa mple.com/", "https://user:s3cret/x@example.com/",
                    "https://user:s3cret@example.com:99999/", "https://user:s3cret@256.1.1.1/"]:
            with self.subTest(url=url):
                found = findings({"url": url})
                self.assertEqual([code for code, _ in found], [URL_CODE])
                self.assertNotIn("s3cret", found[0][1])


class NameTests(unittest.TestCase):
    def test_names(self):
        for name in ["example.com", "example", "EXAMPLE.COM", "exаmple.com",
                     "xn--exmple-4nf.com", "例え.テスト", "example。com",
                     "examp1e", "a-b.example", "a" * 253, "123.example", "co.uk"]:
            with self.subTest(name=name):
                self.assertIsNone(name_reason(name))

    def test_not_names(self):
        for name in [42, None, True, [], {}, "", "https://example.com/", "example.com:443",
                     "user@example.com", "example.com/", "exa mple", "example%2ecom",
                     "example.com.", ".example.com", "a..b", "example。", "192.168.1.1",
                     "3232235777", "example.123", "example.0x1", "example.0x1f", "xn--a", "a" * 254, "%FF",
                     "�"]:
            with self.subTest(name=name):
                self.assertTrue(name_reason(name))


class ArgumentTests(unittest.TestCase):
    def test_the_arguments_are_closed(self):
        self.assertEqual(codes({"url": "https://example.com/", "strict": True}), [ARG_CODE])
        self.assertEqual(codes({"compare_to": ["example.com"]}), [ARG_CODE])
        self.assertEqual(codes({}), [ARG_CODE])
        self.assertEqual(codes(None), [ARG_CODE])
        self.assertEqual(codes("https://example.com/"), [ARG_CODE])
        self.assertEqual(codes({"url": "https://example.com/", "compare_to": ["example.com"]}), [])

    def test_compare_to_holds_one_to_sixty_four_names(self):
        url = "https://example.com/"
        self.assertEqual(codes({"url": url, "compare_to": ["example.com"]}), [])
        self.assertEqual(codes({"url": url, "compare_to": [f"e{i}.com" for i in range(64)]}), [])
        for value in ["example.com", None, 42, {"name": "example.com"}, [],
                      [f"e{i}.com" for i in range(65)], ["example.com", "https://example.com/"],
                      ["192.168.1.1"], [42]]:
            with self.subTest(compare_to=value):
                self.assertEqual(set(codes({"url": url, "compare_to": value})), {NAME_CODE})

    def test_dynamic_parts_are_judged_at_run(self):
        for args in [{"url": "${{ inputs.link }}"},
                     {"url": "https://${{ inputs.host }}/"},
                     {"url": "${{ inputs.link }}", "compare_to": "${{ inputs.brands }}"},
                     {"url": "https://example.com/", "compare_to": ["${{ inputs.brand }}"]},
                     {"url": "https://example.com/", "compare_to": ["example.com", "${{ with.x }}"]}]:
            with self.subTest(args=args):
                self.assertEqual(findings(args), [])

    def test_unknown_never_hides_a_bad_literal_sibling(self):
        for args, expected in [
                ({"url": "${{ inputs.link }}", "strict": True}, [ARG_CODE]),
                ({"url": "${{ inputs.link }}", "compare_to": []}, [NAME_CODE]),
                ({"url": "${{ inputs.link }}", "compare_to": ["exa mple"]}, [NAME_CODE]),
                ({"url": "https://exa mple.com/", "compare_to": "${{ inputs.brands }}"}, [URL_CODE]),
                ({"url": "https://example.com/", "compare_to": ["${{ inputs.b }}", "a..b"]}, [NAME_CODE]),
                ({"url": "https://example.com/", "compare_to": ["${{ inputs.b }}"] * 65}, [NAME_CODE])]:
            with self.subTest(args=args):
                self.assertEqual(codes(args), expected)

    def test_every_finding_is_reported(self):
        found = codes({"url": "https://exa mple.com/", "compare_to": ["", "example.com", "1.2.3.4"],
                       "extra": 1})
        self.assertEqual(sorted(found), sorted([ARG_CODE, URL_CODE, NAME_CODE, NAME_CODE]))


if __name__ == "__main__":
    unittest.main()
