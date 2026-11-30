package example.bloodhound.bh01;

import java.util.Map;

public final class UnmappedSdkService {
    public interface CatalogSdk {
        Map<String, Object> item(String itemId);
    }

    private final CatalogSdk catalog;

    public UnmappedSdkService(CatalogSdk catalog) {
        this.catalog = catalog;
    }

    public Map<String, Object> item(String itemId) {
        return catalog.item(itemId);
    }
}
