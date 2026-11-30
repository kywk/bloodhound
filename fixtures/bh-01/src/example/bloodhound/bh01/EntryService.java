package example.bloodhound.bh01;

import java.util.Map;

public final class EntryService {
    private final JsonHttpClient http;

    public EntryService(JsonHttpClient http) {
        this.http = http;
    }

    public Map<String, Object> item(String itemId, boolean callback) {
        Map<String, Object> summary = http.get("/summary/v1/items/" + itemId);
        String region = (String) summary.get("region");
        Map<String, Object> relay = http.get("/relay/v1/items/" + itemId + "?callback=" + callback);
        Object item = relay.get("item");
        return region == null ? Map.of("item", item) : Map.of("region", region, "item", item);
    }
}
