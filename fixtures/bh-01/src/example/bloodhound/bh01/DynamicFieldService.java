package example.bloodhound.bh01;

import java.util.Map;

public final class DynamicFieldService {
    private final JsonHttpClient http;

    public DynamicFieldService(JsonHttpClient http) {
        this.http = http;
    }

    public Map<String, Object> item(String itemId, String fieldName) {
        Map<String, Object> response = http.get("/catalog/v1/items/" + itemId);
        Object value = response.get(fieldName);
        return value == null ? Map.of() : Map.of("value", value);
    }
}
