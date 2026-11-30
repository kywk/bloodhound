package example.bloodhound.bh01;

import java.util.Map;

public final class SdkTitleService {
    private final StrictCatalogSdk catalog;

    public SdkTitleService(StrictCatalogSdk catalog) {
        this.catalog = catalog;
    }

    public Map<String, Object> item(String itemId) {
        return Map.of("title", catalog.item(itemId).title());
    }
}
