package example.bloodhound.bh01;

import java.util.Map;

public final class CallbackRelayService {
    private final JsonHttpClient http;

    public CallbackRelayService(JsonHttpClient http) {
        this.http = http;
    }

    public Map<String, Object> item(String itemId, boolean callback) {
        if (callback) {
            Map<String, Object> entry = http.get("/entry/v1/items/" + itemId + "?callback=false");
            return Map.of("item", entry.get("item"));
        }
        return Map.of("item", http.get("/catalog/v1/items/" + itemId));
    }
}
