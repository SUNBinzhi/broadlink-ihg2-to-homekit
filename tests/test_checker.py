import json
import unittest
from unittest.mock import patch

from tools import check as c


class Checker(unittest.TestCase):
    def setUp(self):
        self.rows = c.inventory(c.load(c.DEMO))
        self.device = self.rows[0]
        self.device["additionalApplianceDetails"] = {"did": "dummy"}
        self.session = dict(url="https://app-service-chn-test.ibroadlink.com" + c.PATH,
                            headers={key: "dummy" for key in c.HEADERS}, cookie="dummy")

    def test_offline(self):
        report = c.counts(self.rows)
        self.assertEqual(report["entries"], 2)
        self.assertNotIn("dummy", json.dumps(report))
        self.assertNotIn("示例", str(report))
        self.assertRaises(c.Issue, c.inventory, [self.device] * 2)
        for bad in [None, [], {}, [1], [{"roomName": []}]]:
            self.assertRaises(c.Issue, c.inventory, bad)

    @patch.object(c, "HTTPSConnection")
    def test_blocked(self, connect):
        for url in ["http://example.org", self.session["url"] + "?foo",
                    "https://app-service-chn-x.ibroadlink.com.example.org" + c.PATH]:
            self.assertRaises(c.Issue, c.query, dict(self.session, url=url), self.device)
        self.assertRaises(c.Issue, c.query, self.session, self.rows[1])
        self.assertRaises(c.Issue, c.session, c.load(c.DEMO.with_name("session.json.example")))
        connect.assert_not_called()

    @patch.object(c, "HTTPSConnection")
    def test_query(self, connect):
        conn = connect.return_value
        resp = conn.getresponse.return_value
        resp.status = 200
        resp.read.return_value = json.dumps(dict(header=dict(name="ReportStateConfirmation"),
                                                 payload=dict(attributes=[dict(name="power", value=0)])))
        self.session["headers"]["Host"] = "example.org"
        self.assertIn("成功", c.query(self.session, self.device))
        conn.request.assert_called_once()
        method, path, body, headers = conn.request.call_args.args
        self.assertEqual((method, path), ("POST", c.PATH))
        self.assertNotIn("host", {k.lower() for k in headers})
        self.assertEqual(json.loads(body)["header"]["name"], "ReportStateRequest")
        conn.close.assert_called_once()

    @patch.object(c, "HTTPSConnection")
    def test_errors(self, connect):
        resp = connect.return_value.getresponse.return_value
        for code in [302, 401, 403, 500, 200]:
            resp.status = code
            resp.read.return_value = b'dummy'
            with self.assertRaises(c.Issue) as err:
                c.query(self.session, self.device)
            self.assertNotIn("dummy", str(err.exception))

    @patch.object(c, "HTTPSConnection")
    def test_cloud_inventory(self, connect):
        conn = connect.return_value
        resp = conn.getresponse.return_value
        resp.status = 200
        payload = dict(discoveredAppliances=self.rows)
        def answer(name="DiscoverAppliancesResponse"):
            resp.read.return_value = json.dumps(dict(header=dict(name=name), payload=payload))
            return c.discover(self.session)
        self.assertEqual(answer(), self.rows)
        method, path, body, headers = conn.request.call_args.args
        self.assertEqual((method, path), ("POST", c.PATH))
        self.assertEqual(json.loads(body)["payload"], {"cookie":"dummy"})
        self.assertEqual(json.loads(body)["header"]["name"], "DiscoverAppliancesRequest")
        self.assertRaises(c.Issue, answer, "ReportStateConfirmation")
        for value in [[], None, {}, [self.device, self.device], [{"bad":"dummy"}]]:
            payload["discoveredAppliances"] = value
            self.assertRaises(c.Issue, answer)
        for status in [302, 401, 403, 500]:
            resp.status = status
            self.assertRaises(c.Issue, answer)

    def test_window_names(self):
        from tools import scan
        rows = scan.candidates(["客 厅 主 灯 已 开 启", "客厅主灯", "主卧窗帘", "次卧空调",
                                "全部设备", "厨房灯带2", "打开客厅灯", "温湿度计", "灯光", None])
        self.assertEqual([r["roomName"] for r in rows], ["客厅","主卧","次卧","厨房","待核对"])
        self.assertEqual(rows[1]["applianceTypes"], ["CURTAIN"])
        self.assertRaises(c.Issue, c.inventory, rows)
        self.assertNotIn("客厅", str(c.counts(rows)))

    def test_window_guard(self):
        from tools import scan
        with patch.object(scan.Path, "is_file", return_value=True), patch.object(scan.subprocess, "run") as run:
            for code in [2,3,4,5,6,7,9]:
                run.return_value.returncode = code
                self.assertRaises(ValueError, scan.helper)
            run.return_value.returncode = 0
            run.return_value.stdout = json.dumps(["书房灯","书房灯"]).encode()
            self.assertEqual(len(scan.helper()), 1)
