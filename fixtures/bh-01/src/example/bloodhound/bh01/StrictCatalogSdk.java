package example.bloodhound.bh01;

import java.util.Map;

public final class StrictCatalogSdk {
    public enum Availability {
        AVAILABLE,
        SOLD_OUT
    }

    public record Item(String title, Availability availability) {
    }

    private final JsonHttpClient http;

    public StrictCatalogSdk(JsonHttpClient http) {
        this.http = http;
    }

    public Item item(String itemId) {
        return decode(http.get("/catalog/v1/items/" + itemId));
    }

    private static Item decode(Map<String, Object> response) {
        Availability availability = Availability.valueOf((String) response.get("availability"));
        return new Item((String) response.get("title"), availability);
    }
}
