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
                kind, host, rows, extra = rx.messages.get(timeout=3)
                self.assertEqual((kind,len(rows)), ("inventory",2))
                self.assertIsNone(extra)
                self.assertNotIn("additionalApplianceDetails", rows[0])
            finally:
                rx.close()
            self.assertFalse(path.exists())


    def test_session_capture(self):
        from tools import ihg_events as events
        from types import SimpleNamespace
        host = "app-service-chn-test.ibroadlink.com"
        hdrs = {k: "value-" + k for k in events.SESSION_HEADERS}
        req = SimpleNamespace(host=host, scheme="https", method="POST", path=c.PATH,
                              headers=hdrs,
                              content=json.dumps({"payload": {"cookie": "cookieval"}}).encode())
        got = events.session_of(req)
        self.assertEqual(got["cookie"], "cookieval")
        self.assertEqual(got["headers"]["loginsession"], "value-loginsession")
        self.assertEqual(got["url"], "https://" + host + c.PATH)
        self.assertEqual(c.session(got)[0], host)
        bad = SimpleNamespace(host=host, scheme="https", method="POST", path=c.PATH,
                              headers={}, content=req.content)
        self.assertIsNone(events.session_of(bad))

    def test_adapter_sends_capture(self):
        from tools import ihg_events as events
        from types import SimpleNamespace
        host = "app-service-chn-test.ibroadlink.com"
        headers = {k: "v" for k in events.SESSION_HEADERS}
        req = SimpleNamespace(host=host, scheme="https", method="POST", path=c.PATH,
                              headers=headers,
                              content=json.dumps({"payload": {"cookie": "cookieval"}}).encode())
        data = dict(header=dict(name="DiscoverAppliancesResponse"),
                    payload=dict(discoveredAppliances=self.rows))
        res = SimpleNamespace(status_code=200, content=json.dumps(data).encode())
        with patch.object(events, "active", return_value={"port": 1}), \
                patch.object(events, "send") as send:
            events.Adapter().response(SimpleNamespace(request=req, response=res))
            kinds = [call.args[1]["kind"] for call in send.call_args_list]
            self.assertEqual(kinds, ["inventory", "capture"])
            cap = send.call_args_list[1].args[1]
            self.assertEqual(cap["session"]["cookie"], "cookieval")
            self.assertEqual(len(cap["rows"]), 2)
            self.assertIn("additionalApplianceDetails", cap["rows"][0])

    def test_listener_accepts_capture(self):
        from tools import listener as l
        from pathlib import Path
        from tempfile import TemporaryDirectory
        with TemporaryDirectory() as directory:
            path = Path(directory) / "active.json"
            rx = l.Listener(path)
            try:
                with patch.object(l.events, "descriptor", return_value=path):
                    config = l.events.active()
                l.events.send(config, dict(kind="capture", host="app-service-chn-test.ibroadlink.com",
                                           rows=self.rows, session={"cookie": "x", "headers": {}}))
                kind, host, rows, session = rx.messages.get(timeout=3)
                self.assertEqual((kind, len(rows)), ("capture", 2))
                self.assertEqual(session["cookie"], "x")
            finally:
                rx.close()

    def test_proxy_snapshot_parsing(self):
        from tools import wechat_capture as w
        text = "Enabled: No\nServer: 127.0.0.1\nPort: 8080\nAuthenticated Proxy Enabled: 0\n"
        self.assertEqual(w._parse_mac_proxy(text),
                         {"enabled": False, "server": "127.0.0.1", "port": 8080})
        text = "Enabled: Yes\nServer: 10.0.0.5\nPort: 3128\n"
        self.assertEqual(w._parse_mac_proxy(text),
                         {"enabled": True, "server": "10.0.0.5", "port": 3128})


    def test_recovery_writes_and_restores(self):
        from tools import wechat_capture as w
        from pathlib import Path
        from tempfile import TemporaryDirectory
        with TemporaryDirectory() as directory:
            with patch.object(w, "cache_dir", return_value=Path(directory)), \
                    patch.object(w, "proxy_restore") as restore:
                w._write_recovery({"Wi-Fi": {"web": {"enabled": False}}}, 0)
                self.assertTrue(w.recover())
                restore.assert_called_once()
                self.assertFalse(w._recovery_path().exists())
                self.assertFalse(w.recover())



    def test_inventory_skips_unnamed_rows(self):
        unnamed = dict(self.rows[0], friendlyName="", applianceTypes=[""])
        self.assertEqual(c.inventory([self.rows[0], unnamed]), [self.rows[0]])
        self.assertRaises(c.Issue, c.inventory, [unnamed])

    def test_event_skips_unnamed_rows(self):
        from tools import ihg_events as events
        unnamed = dict(self.rows[0], friendlyName="", applianceTypes=[""])
        data = dict(header=dict(name="DiscoverAppliancesResponse"),
                    payload=dict(discoveredAppliances=[self.rows[0], unnamed]))
        item = events.event("host", data)
        self.assertEqual(item["kind"], "inventory")
        self.assertEqual(len(item["rows"]), 1)

    def test_activity_carries_session(self):
        from tools import ihg_events as events
        from types import SimpleNamespace
        host = "app-service-chn-test.ibroadlink.com"
        headers = {k: "v" for k in events.SESSION_HEADERS}
        req = SimpleNamespace(host=host, scheme="https", method="POST", path=c.PATH,
                              headers=headers,
                              content=json.dumps({"payload": {"cookie": "ck"}}).encode())
        data = dict(header=dict(name="ReportStateConfirmation"), payload=dict(attributes=[]))
        res = SimpleNamespace(status_code=200, content=json.dumps(data).encode())
        with patch.object(events, "active", return_value={"port": 1}), \
                patch.object(events, "send") as send:
            events.Adapter().response(SimpleNamespace(request=req, response=res))
            item = send.call_args.args[1]
            self.assertEqual(item["kind"], "activity")
            self.assertEqual(item["session"]["cookie"], "ck")


    @patch.object(c, "HTTPSConnection")
    def test_switch_test(self, connect):
        conn = connect.return_value
        resp = conn.getresponse.return_value
        resp.status = 200
        on = dict(header=dict(name="ReportStateConfirmation"),
                  payload=dict(attributes=[dict(name="turnOnState", value="ON")]))
        conf = dict(header=dict(name="TurnOffConfirmation"), payload={})
        off = dict(header=dict(name="ReportStateConfirmation"),
                   payload=dict(attributes=[dict(name="turnOnState", value="OFF")]))
        resp.read.side_effect = [json.dumps(x).encode() for x in (on, conf, off)]
        row = dict(self.rows[0], actions=["turnOn", "turnOff"])
        with patch.object(c.time, "sleep"):
            msg = c.switch_test(self.session, row)
        self.assertIn("开关测试成功", msg)
        calls = conn.request.call_args_list
        self.assertEqual(len(calls), 3)
        self.assertEqual(json.loads(calls[0].args[2])["header"]["name"], "ReportStateRequest")
        self.assertEqual(json.loads(calls[1].args[2])["header"]["name"], "TurnOffRequest")
        self.assertEqual(json.loads(calls[1].args[2])["header"]["namespace"],
                         "DuerOS.ConnectedHome.Control")
        self.assertRaises(c.Issue, c.switch_test, self.session,
                          dict(self.rows[0], actions=["turnOn"]))


    def test_addon_source_in_sync(self):
        from pathlib import Path
        from tools import ihg_events_source
        original = Path(c.__file__).with_name("ihg_events.py").read_text(encoding="utf-8")
        self.assertEqual(ihg_events_source.SOURCE, original)

    def test_materialize_addon(self):
        from pathlib import Path
        from tempfile import TemporaryDirectory
        from tools import wechat_capture as w, ihg_events_source
        with TemporaryDirectory() as directory:
            with patch.object(w, "cache_dir", return_value=Path(directory)):
                target = w.materialize_addon()
                self.assertEqual(target.read_text(encoding="utf-8"), ihg_events_source.SOURCE)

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
                    self.assertEqual(rx.messages.get(timeout=3), ("activity", host, [], None))
                    kind, service, rows, extra = rx.messages.get(timeout=3)
                    self.assertEqual((kind, service, len(rows)), ("inventory", host, 2))
                    self.assertIsNone(extra)
                    self.assertNotIn("dummy", str(rows))
                finally:
                    rx.close()
                self.assertIsNone(l.events.active())
