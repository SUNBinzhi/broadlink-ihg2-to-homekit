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

    def test_event_adapter(self):
        from tools import ihg_events as events
        from types import SimpleNamespace
        host = "app-service-chn-test.ibroadlink.com"
        request = SimpleNamespace(host=host, scheme="https", method="POST", path=c.PATH)
        flow = SimpleNamespace(request=request, response=SimpleNamespace(status_code=200))
        body = dict(header=dict(name="DiscoverAppliancesResponse"),
                    payload=dict(discoveredAppliances=self.rows, cookie="never"))
        flow.response.content = json.dumps(body).encode()
        with patch.object(events, "active", return_value={"port":1}), patch.object(events, "send") as send:
            request.host = host + ".example.org"
            events.Adapter().response(flow)
            send.assert_not_called()
            request.host = host
            events.Adapter().response(flow)
            result = send.call_args.args[1]
            self.assertEqual(result["kind"], "inventory")
            self.assertEqual(len(result["rows"]), 2)
            self.assertNotIn("never", json.dumps(result))
            self.assertNotIn("additionalApplianceDetails", json.dumps(result))
            self.assertNotIn("dummy", json.dumps(result))
            self.assertEqual(result["rows"][0]["applianceId"], self.device["applianceId"])
            self.assertRaises(c.Issue, c.inventory, result["rows"])

    def test_event_types(self):
        from tools import ihg_events as events
        def make(name, rows):
            return events.event("test", dict(header=dict(name=name),payload=dict(discoveredAppliances=rows)))
        self.assertEqual(make("TurnOnConfirmation", self.rows)["kind"], "activity")
        self.assertEqual(make("ReportStateConfirmation", self.rows)["kind"], "activity")
        for bad in [[], [self.device]*2, [dict(self.device, roomName=None)], [{}]]:
            self.assertEqual(make("DiscoverAppliancesConfirmation", bad)["kind"], "invalid")
        self.assertIsNone(make("unknown", self.rows))

    def test_loopback_and_cleanup(self):
        from tools import listener as l
        from pathlib import Path
        from tempfile import TemporaryDirectory
        with TemporaryDirectory() as directory:
            path = Path(directory)/"active.json"
            rx = l.Listener(path)
            try:
                self.assertRaises(FileExistsError, l.Listener, path)
                with patch.object(l.events, "descriptor", return_value=path):
                    config = l.events.active()
                    self.assertEqual(config, rx.config)
                    with patch.object(l.events.time, "time", return_value=config["until"]+1):
                        self.assertIsNone(l.events.active())
                l.events.send(dict(config,token="wrong"),dict(kind="ready"))
                l.events.send(config,dict(kind="activity",host="example.org"))
                l.events.send(config,dict(kind="inventory",rows=self.rows,host="app-service-chn-test.ibroadlink.com"))
                kind, host, rows = rx.messages.get(timeout=3)
                self.assertEqual((kind,len(rows)), ("inventory",2))
                self.assertNotIn("additionalApplianceDetails", rows[0])
            finally:
                rx.close()
            self.assertFalse(path.exists())

    def test_adapter_to_receiver(self):
        from pathlib import Path
        from tempfile import TemporaryDirectory
        from types import SimpleNamespace
        from tools import listener as l
        host = "app-service-chn-test.ibroadlink.com"
        req = SimpleNamespace(host=host, scheme="https", method="POST", path=c.PATH)
        with TemporaryDirectory() as folder:
            path = Path(folder)/"active.json"
            with patch.object(l.events, "descriptor", return_value=path):
                adapter = l.events.Adapter()
                rx = l.Listener()
                try:
                    for name in ["ReportStateConfirmation", "DiscoverAppliancesResponse"]:
                        data = dict(header=dict(name=name), payload=dict(discoveredAppliances=self.rows))
                        res = SimpleNamespace(status_code=200, content=json.dumps(data).encode())
                        adapter.response(SimpleNamespace(request=req, response=res))
                    self.assertEqual(rx.messages.get(timeout=3), ("activity", host, []))
                    kind, service, rows = rx.messages.get(timeout=3)
                    self.assertEqual((kind, service, len(rows)), ("inventory", host, 2))
                    self.assertNotIn("dummy", str(rows))
                finally:
                    rx.close()
                self.assertIsNone(l.events.active())
