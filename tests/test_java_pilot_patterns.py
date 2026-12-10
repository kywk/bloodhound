"""Synthetic source regressions for routed and typed Java consumers."""

import json
import os
from pathlib import Path
import subprocess
from tempfile import TemporaryDirectory
import unittest
from unittest.mock import patch

from bloodhound.extractor import extract_java, extract_java_snapshots
from bloodhound.snapshot import read_provenance


SOURCE = """\
package example.shipping;

import java.text.MessageFormat;
import java.time.LocalDate;
import java.util.Map;
import java.util.Optional;
import java.util.logging.Logger;
import com.fasterxml.jackson.annotation.JsonProperty;
import com.google.gson.Gson;
import com.google.gson.reflect.TypeToken;
import lombok.Builder;
import lombok.Getter;

public final class Shipping {
    private final JsonClient http = null;
    private final Delivery delivery = null;
    private final Logger logger = Logger.getLogger("shipping");

    interface JsonClient { Map<String, Object> get(String path); }
    interface WireClient { WireReply fetch(String path); }
    interface TextClient { String fetch(String path); }
    interface Delivery { String depot(String code); }
    interface WireReply { WireItem details(); }
    interface WireItem { String depotCode(); }

    static final class DeliveryImpl implements Delivery {
        private final JsonClient http = null;
        @Override public String depot(String code) {
            return (String) http.get("/data/Parcels('" + code + "')?$select=depot").get("depot");
        }
    }

    public Map<String, Object> formatted(String code) {
        return http.get(MessageFormat.format("/data/Parcels(''{0}'')?$select=depot&$format=json", code));
    }

    public Map<String, Object> dated(String code) {
        return Optional.ofNullable(code).map(value -> http.get(String.format(
                "/data/Parcels('%1$s')?week=%2$tY-%<tm", value, LocalDate.of(2026, 1, 2))))
                .orElse(Map.of());
    }

    public Map<String, Object> guarded(String code) {
        String result = "";
        try {
            logger.info("loading");
            result = delivery.depot(code);
        } catch (RuntimeException error) {
            logger.warning("source unavailable");
        }
        return Map.of("hub", result);
    }

    private final WireClient wire = null;
    private final TextClient text = null;

    public Envelope<Map<String, Object>> typed(String code) {
        return Envelope.<Map<String, Object>>ok(Map.of("hub", wire.fetch("/data/Parcels('" + code + "')")
                .details().depotCode()));
    }

    interface Envelope<T> {
        static <U> Envelope<U> ok(U payload) { return null; }
    }

    @Getter static final class Document<T> { private T body; }
    @Getter static final class Parcel { @JsonProperty("depot") private String label; }
    @Builder static final class Summary { private String hub; }

    public Envelope<Summary> token(String code) {
        Document<Parcel> result = new Gson().fromJson(text.fetch("/data/Parcels('" + code + "')"),
                new TypeToken<Document<Parcel>>() {}.getType());
        return Envelope.<Summary>ok(Summary.builder().hub(result.getBody().getLabel()).build());
    }
}
"""

OWNER = "example.shipping.Shipping"

SDK = """\
package example.library;

public final class Transport {
    public Transport(String origin) {}
    public Transport header(String name) { return this; }
    public Request get(String path) { return null; }
    public static final class Request { public Reply execute() { return null; } }
    public static final class Reply { public <T> T asBean(TypeHint<T> type) { return null; } }
    public static class TypeHint<T> {}
}
"""

CLASSPATH_CONSUMER = """\
package example.shipping;

import com.fasterxml.jackson.annotation.JsonProperty;
import example.library.Transport;
import example.library.Transport.TypeHint;
import java.util.Map;
import lombok.Getter;

public final class SDKConsumer {
    @Getter static class Envelope<T> { private T body; }
    @Getter static class Parcel { @JsonProperty("depot") private String label; }

    public Map<String, Object> getItem(Object request) {
        String url = new StringBuilder("/data/Parcels('").append(request.getLegacyKey())
                .append("')?$select=depot&$format=json").toString();
        Envelope<Parcel> item = new Transport("synthetic").header("trace").get(url).execute()
                .asBean(new TypeHint<Envelope<Parcel>>() {});
        return Map.of("hub", item.getBody().getLabel());
    }
}
"""


def endpoint(name, provider, route, *, fields=()):
    return {"id": name, "provider": provider, "protocol": "http", "method": "GET", "route": route,
            "inputs": [["path", "code"]], "outputs": [list(field) for field in fields]}


class JavaPilotPatternTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        with TemporaryDirectory() as scratch:
            root = Path(scratch)
            (root / "Shipping.java").write_text(SOURCE, encoding="utf-8")
            operations = [endpoint("parcel", "catalog", "/data/Parcels('{code}')", fields=(("depot",), ("body", "depot")))]
            operations += [endpoint(name, name, f"/{name}/{{code}}")
                           for name in ("formatted", "guarded", "typed", "token", "dated")]
            profiles = {op["id"]: {"service": op["provider"], "handlers": {
                op["id"]: {"method": f"{OWNER}#{op['id']}(java.lang.String)", "parameters": {"code": ["path", "code"]}},
            }} for op in operations if op["id"] != "parcel"}
            config = {
                "repo": "example/shipping", "sources": ["Shipping.java"], "operations": operations, "snapshots": profiles,
                "http_clients": {
                    f"{OWNER}.JsonClient#get(java.lang.String)": {"method": "GET", "response": "decoded_map"},
                    f"{OWNER}.WireClient#fetch(java.lang.String)": {"method": "GET", "response": "opaque"},
                    f"{OWNER}.TextClient#fetch(java.lang.String)": {"method": "GET", "response": "opaque"},
                },
                "java": {
                    "accessors": {
                        f"{OWNER}.WireReply#details()": {"path": ["body"]},
                        f"{OWNER}.WireItem#depotCode()": {"path": ["depot"]},
                    },
                    "wrappers": {f"{OWNER}.Envelope#ok(java.lang.Object)": {"argument": 0, "path": ["result"]}},
                },
            }
            cls.snapshots = extract_java_snapshots(root, config, profiles, commit="c" * 40)

    @staticmethod
    def facts(snapshot, kind=None):
        evidence = {item["id"]: item for item in snapshot["evidence"]}
        for relation in snapshot["relations"]:
            if kind is None or relation["kind"] == kind:
                for identifier in relation["evidence_ids"]:
                    source = evidence[identifier]
                    details = read_provenance(source)
                    yield {**details["relation"], "evidence": {**source, **details}}

    def relations(self, name, kind):
        return list(self.facts(self.snapshots[name], kind))

    def test_message_format_resolves_embedded_quoted_key_and_query(self):
        call, = self.relations("formatted", "call")
        self.assertEqual(call["target"]["operation"], "catalog:GET /data/Parcels('{code}')")
        self.assertEqual(call["evidence"]["parameters"]["query"], {"$select": "depot", "$format": "json"})
        field = next(use for use in self.relations("formatted", "forward") if use["target"].get("path") == ["path", "code"])
        self.assertEqual(field["source"]["path"], ["path", "code"])

    def test_indexed_date_format_keeps_call_inside_inline_callback(self):
        call, = self.relations("dated", "call")
        self.assertEqual(call["target"]["operation"], "catalog:GET /data/Parcels('{code}')")
        args = [rel["target"].get("path") for rel in self.relations("dated", "forward")]
        self.assertIn(["query", "week"], args)
        self.assertNotIn("unresolved_format", {gap["kind"] for gap in self.snapshots["dated"]["coverage_gaps"]})

    def test_try_and_logger_preserve_interface_source_body(self):
        calls = self.relations("guarded", "call")
        call, = calls
        self.assertIn("DeliveryImpl#depot", call["evidence"]["symbol"])
        flow, = [relation for relation in self.relations("guarded", "forward")
                 if relation["target"].get("direction") == "output"]
        self.assertEqual(flow["source"]["path"], ["hub"])
        self.assertEqual(flow["target"]["path"], ["depot"])
        self.assertIn("unverified_dispatch", {gap["kind"] for gap in self.snapshots["guarded"]["coverage_gaps"]})

    def test_opaque_result_can_supply_explicit_mapped_accessors_under_generic_wrapper(self):
        flow, = [relation for relation in self.relations("typed", "forward")
                 if relation["target"].get("direction") == "output"]
        self.assertEqual(flow["source"]["path"], ["result", "hub"])
        self.assertEqual(flow["target"]["path"], ["body", "depot"])
        reads = self.relations("typed", "read")
        read = next(relation for relation in reads if relation["target"]["path"] == ["body", "depot"])
        self.assertIn(".details().depotCode()", SOURCE.splitlines()[read["evidence"]["line"] - 1])
        self.assertIn("opaque_decoder", {gap["kind"] for gap in self.snapshots["typed"]["coverage_gaps"]})

    def test_generic_type_token_carries_generated_bean_accessors_and_builder_projection(self):
        flows = self.relations("token", "forward")
        output, = [flow for flow in flows if flow["source"].get("path") == ["result", "hub"]]
        self.assertEqual(output["target"]["path"], ["body", "depot"])
        self.assertIn(".hub(", SOURCE.splitlines()[output["evidence"]["line"] - 1])
        self.assertIn("java_diagnostic", {gap["kind"] for gap in self.snapshots["token"]["coverage_gaps"]})

    def test_classpath_and_explicit_fluent_mapping_preserve_real_sdk_call_and_type_token(self):
        with TemporaryDirectory() as scratch:
            root = Path(scratch)
            (root / "SDKConsumer.java").write_text(CLASSPATH_CONSUMER, encoding="utf-8")
            sdk = root / "Transport.java"
            sdk.write_text(SDK, encoding="utf-8")
            output = root / "sdk-classes"
            subprocess.run(["javac", "--release", "17", "-d", str(output), str(sdk)], check=True)
            config = {
                "repo": "example/shipping", "sources": ["SDKConsumer.java"],
                "operations": [endpoint("parcel", "catalog", "/data/Parcels('{code}')", fields=(("body", "depot"),)),
                               endpoint("consumer", "consumer", "/shipments")],
                "snapshots": {"consumer": {"service": "consumer", "handlers": {
                    "consumer": {"method": "example.shipping.SDKConsumer#getItem(java.lang.Object)"},
                }}},
                "http_clients": {"example.library.Transport#get(java.lang.String)": {"method": "GET", "response_methods": {
                    "execute": {"path": []}, "asBean/1": {"path": [], "type_argument": 0},
                }}},
                "java": {"type_tokens": ["example.library.Transport.TypeHint"]},
            }
            classpath = {**config, "java": {**config["java"], "classpath": [output.name]}}
            typed = extract_java(root, classpath, "consumer", commit="d" * 40)
            deployment = root / "deployment.json"
            deployment.write_text(json.dumps({config["repo"]: {"java": {"passthrough": {
                "example.library.Transport#header/1": {"input": "receiver"},
            }}}}), encoding="utf-8")
            with patch.dict(os.environ, {"BLOODHOUND_JAVA_CONFIG": str(deployment)}):
                mapped = extract_java(root, config, "consumer", commit="d" * 40)

        for snapshot in (typed, mapped):
            with self.subTest(config_digest=snapshot["config_digest"]):
                call, = self.facts(snapshot, "call")
                self.assertEqual(call["target"]["operation"], "catalog:GET /data/Parcels('{code}')")
                self.assertEqual(call["evidence"]["parameters"]["query"], {"$select": "depot", "$format": "json"})
                flow, = [rel for rel in self.facts(snapshot, "forward") if rel["source"].get("path") == ["hub"]]
                self.assertEqual(flow["target"]["path"], ["body", "depot"])
                self.assertIn("untyped_builder_argument", {gap["kind"] for gap in snapshot["coverage_gaps"]})


if __name__ == "__main__":
    unittest.main()
