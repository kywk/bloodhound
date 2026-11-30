package example.bloodhound.bh01;

import java.util.Map;

public final class RelayService {
    private final JsonHttpClient http;

    public RelayService(JsonHttpClient http) {
        this.http = http;
    }

    public Map<String, Object> item(String itemId) {
        return Map.of("item", http.get("/catalog/v1/items/" + itemId));
    }
}
