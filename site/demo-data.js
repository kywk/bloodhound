// Synthetic demo scenarios mirroring fixtures/go-demo/catalog.json and docs/requirements/spec.md.
export const VERDICTS = {
  affected: { label: '有影響', icon: 'affected' },
  unknown: { label: '待確認', icon: 'unknown' },
  excluded: { label: '已排除', icon: 'excluded' }
};

export const SCENARIOS = {
  tax: {
    id: 'tax',
    title: '金額改為含稅',
    subtitle: '追蹤計算與顯示',
    icon: 'chart',
    environment: 'demo',
    operation: {
      protocol: 'SAP',
      service: 'ERP-demo',
      name: 'Z_DEMO_ORDER',
      version: '2026.12',
      module: 'SD'
    },
    changes: [
      {
        num: '#1',
        kind: '語意變更',
        direction: '輸出',
        field: 'ORDER.AMOUNT',
        type: 'decimal',
        before: '未稅金額',
        after: '含稅金額'
      }
    ],
    stats: {
      services: 2,
      apis: 2,
      screens: 2,
      affected: 4,
      unknown: 2,
      excluded: 1
    },
    summaryText: [
      'Bloodhound 影響分析摘要',
      '環境：demo｜上游操作：ERP-demo · Z_DEMO_ORDER@2026.12',
      '變更 #1：語意變更（輸出）ORDER.AMOUNT：未稅金額 → 含稅金額',
      '統計：服務 2、API 2、前端功能 2｜有影響 4、待確認 2、已排除 1',
      '',
      '【有影響】',
      '- billing · GET /invoices/{id}@1.4.0：衍生 total，存在重複課稅風險',
      '- portal · 結帳確認@3.0.0：直接顯示 invoice.total',
      '- portal · 訂單明細@3.0.0：直接顯示 order.amount',
      '- orders · GET /orders/{id}@2.1.0：改名為 amount 並轉傳',
      '',
      '【待確認】',
      '- audit · POST /audit@1.1.0：執行期動態鍵值存取，需人工查證',
      '- receipts · GET /receipts/{id}@1.0.0：嚴格解析器未明示此欄位用途',
      '',
      '提醒：尚有 2 條待確認路徑，這不代表沒有影響。'
    ].join('\n'),
    paths: [
      {
        id: 'tax-billing',
        verdict: 'affected',
        route: ['ERP-demo', 'orders', 'billing'],
        hopsCount: 2,
        changeRefs: ['#1 ORDER.AMOUNT'],
        endpoint: 'billing · GET /invoices/{id}@1.4.0',
        risk: '此處會再乘稅率因子。若上游改送含稅金額，可能重複課稅。',
        reason: 'billing@1.4.0 將 order.amount 乘上 taxFactor 衍生 total，語意改為含稅後會造成重複計稅。',
        defaultOpen: true,
        hops: [
          {
            service: 'orders',
            op: 'GET /orders/{id}',
            version: '2.1.0',
            field: 'ORDER.AMOUNT → amount',
            use: '轉傳（forward）：將 SAP 輸出欄位 ORDER.AMOUNT 對應至回應欄位 amount。',
            file: 'OrderClient.java:2',
            excerpt: 'response.amount = data.ORDER.AMOUNT;',
            context: [
              '1 | // ERP-demo Z_DEMO_ORDER@2026.12 -> orders@2.1.0',
              '2 | response.amount = data.ORDER.AMOUNT;',
              '3 | response.currency = data.ORDER.CURRENCY;',
              '4 | response.status = data.ORDER.STATUS;'
            ]
          },
          {
            service: 'billing',
            op: 'GET /invoices/{id}',
            version: '1.4.0',
            field: 'amount → total',
            use: '衍生計算（derive）：以 amount 乘以稅率因子產生發票總額 total。',
            file: 'InvoiceService.java:1',
            excerpt: 'total = order.amount.multiply(taxFactor);',
            context: [
              '1 | total = order.amount.multiply(taxFactor);',
              '2 | String currency = order.currency;'
            ]
          }
        ]
      },
      {
        id: 'tax-checkout',
        verdict: 'affected',
        route: ['ERP-demo', 'orders', 'billing', 'portal'],
        hopsCount: 3,
        changeRefs: ['#1 ORDER.AMOUNT'],
        endpoint: 'portal · 結帳確認@3.0.0',
        risk: '沿用 billing@1.4.0 衍生之 total，畫面顯示金額將受重複課稅影響。',
        reason: '結帳確認畫面直接格式化並顯示 invoice.total。',
        hops: [
          {
            service: 'orders',
            op: 'GET /orders/{id}',
            version: '2.1.0',
            field: 'ORDER.AMOUNT → amount',
            use: '轉傳（forward）：對應至 HTTP 回應欄位 amount。',
            file: 'OrderClient.java:2',
            excerpt: 'response.amount = data.ORDER.AMOUNT;',
            context: [
              '1 | // ERP-demo Z_DEMO_ORDER@2026.12 -> orders@2.1.0',
              '2 | response.amount = data.ORDER.AMOUNT;',
              '3 | response.currency = data.ORDER.CURRENCY;'
            ]
          },
          {
            service: 'billing',
            op: 'GET /invoices/{id}',
            version: '1.4.0',
            field: 'amount → total',
            use: '衍生計算（derive）：乘以稅率因子輸出 total。',
            file: 'InvoiceService.java:1',
            excerpt: 'total = order.amount.multiply(taxFactor);',
            context: [
              '1 | total = order.amount.multiply(taxFactor);',
              '2 | String currency = order.currency;'
            ]
          },
          {
            service: 'portal',
            op: '結帳確認',
            version: '3.0.0',
            field: 'total',
            use: '畫面顯示（display）：以 formatMoney 呈現最終應付金額。',
            file: 'Checkout.vue:1',
            excerpt: '<p>{{ formatMoney(invoice.total, invoice.currency) }}</p>',
            context: [
              '1 | <p>{{ formatMoney(invoice.total, invoice.currency) }}</p>'
            ]
          }
        ]
      },
      {
        id: 'tax-order-ui',
        verdict: 'affected',
        route: ['ERP-demo', 'orders', 'portal'],
        hopsCount: 2,
        changeRefs: ['#1 ORDER.AMOUNT'],
        endpoint: 'portal · 訂單明細@3.0.0',
        reason: '訂單明細畫面直接呈現 order.amount，未稅改含稅會改變使用者看到的金額標示。',
        hops: [
          {
            service: 'orders',
            op: 'GET /orders/{id}',
            version: '2.1.0',
            field: 'ORDER.AMOUNT → amount',
            use: '轉傳（forward）：對應至 HTTP 回應欄位 amount。',
            file: 'OrderClient.java:2',
            excerpt: 'response.amount = data.ORDER.AMOUNT;',
            context: [
              '2 | response.amount = data.ORDER.AMOUNT;'
            ]
          },
          {
            service: 'portal',
            op: '訂單明細',
            version: '3.0.0',
            field: 'amount',
            use: '畫面顯示（display）：直接輸出訂單金額與幣別。',
            file: 'OrderView.vue:1',
            excerpt: '<p>{{ order.amount }} {{ order.currency }}</p>',
            context: [
              '1 | <p>{{ order.amount }} {{ order.currency }}</p>',
              '2 | <button v-if="order.status === \'OPEN\'">修改</button>'
            ]
          }
        ]
      },
      {
        id: 'tax-orders',
        verdict: 'affected',
        route: ['ERP-demo', 'orders'],
        hopsCount: 1,
        changeRefs: ['#1 ORDER.AMOUNT'],
        endpoint: 'orders · GET /orders/{id}@2.1.0',
        reason: 'orders 直接將 ORDER.AMOUNT 轉傳為對外 API 的 amount 欄位，輸出語意同步改變。',
        hops: [
          {
            service: 'orders',
            op: 'GET /orders/{id}',
            version: '2.1.0',
            field: 'ORDER.AMOUNT → amount',
            use: '轉傳（forward）：未重新換算，直接輸出至 amount。',
            file: 'OrderClient.java:2',
            excerpt: 'response.amount = data.ORDER.AMOUNT;',
            context: [
              '2 | response.amount = data.ORDER.AMOUNT;'
            ]
          }
        ]
      },
      {
        id: 'tax-audit',
        verdict: 'unknown',
        route: ['ERP-demo', 'orders', 'audit'],
        hopsCount: 2,
        changeRefs: ['#1 ORDER.AMOUNT'],
        endpoint: 'audit · POST /audit@1.1.0',
        reason: 'audit 使用執行期變數 runtimeKey 讀取欄位，靜態分析無法確認是否依賴 amount 語意。',
        hops: [
          {
            service: 'orders',
            op: 'GET /orders/{id}',
            version: '2.1.0',
            field: 'ORDER.AMOUNT → amount',
            use: '轉傳（forward）：輸出至回應物件。',
            file: 'OrderClient.java:2',
            excerpt: 'response.amount = data.ORDER.AMOUNT;',
            context: ['2 | response.amount = data.ORDER.AMOUNT;']
          },
          {
            service: 'audit',
            op: 'POST /audit',
            version: '1.1.0',
            field: '*',
            use: '動態讀取（unknown）：透過執行期鍵值存取物件屬性。',
            file: 'Audit.java:1',
            excerpt: 'write(order.get(runtimeKey));',
            context: ['1 | write(order.get(runtimeKey));']
          }
        ]
      },
      {
        id: 'tax-receipts',
        verdict: 'unknown',
        route: ['ERP-demo', 'orders', 'receipts'],
        hopsCount: 2,
        changeRefs: ['#1 ORDER.AMOUNT'],
        endpoint: 'receipts · GET /receipts/{id}@1.0.0',
        reason: 'receipts 啟用嚴格解析且未見明確忽略 amount 的完整證據，保留為待確認。',
        hops: [
          {
            service: 'orders',
            op: 'GET /orders/{id}',
            version: '2.1.0',
            field: 'ORDER.AMOUNT → amount',
            use: '轉傳（forward）：輸出至回應物件。',
            file: 'OrderClient.java:2',
            excerpt: 'response.amount = data.ORDER.AMOUNT;',
            context: ['2 | response.amount = data.ORDER.AMOUNT;']
          },
          {
            service: 'receipts',
            op: 'GET /receipts/{id}',
            version: '1.0.0',
            field: '*',
            use: '嚴格解析（strict）：缺少對 amount 的完整排除證據。',
            file: 'Receipt.java:1',
            excerpt: 'mapper.enable(FAIL_ON_UNKNOWN_PROPERTIES);',
            context: [
              '1 | mapper.enable(FAIL_ON_UNKNOWN_PROPERTIES);',
              '2 | return Status.valueOf(dto.status);'
            ]
          }
        ]
      },
      {
        id: 'tax-status',
        verdict: 'excluded',
        route: ['ERP-demo', 'orders', 'status'],
        hopsCount: 2,
        changeRefs: ['#1 ORDER.AMOUNT'],
        endpoint: 'status · GET /orders/{id}/status@1.0.0',
        reason: 'status 明確容許未知欄位且只投影 status，具備完整證據可排除影響。',
        hops: [
          {
            service: 'orders',
            op: 'GET /orders/{id}',
            version: '2.1.0',
            field: 'ORDER.AMOUNT → amount',
            use: '轉傳（forward）：輸出至回應物件。',
            file: 'OrderClient.java:2',
            excerpt: 'response.amount = data.ORDER.AMOUNT;',
            context: ['2 | response.amount = data.ORDER.AMOUNT;']
          },
          {
            service: 'status',
            op: 'GET /orders/{id}/status',
            version: '1.0.0',
            field: 'amount',
            use: '明確忽略（ignore · 完整證據）：僅解析並回傳 status 欄位。',
            file: 'Status.java:1',
            excerpt: 'return parseIgnoringUnknown(order).status;',
            context: ['1 | return parseIgnoringUnknown(order).status;']
          }
        ]
      }
    ]
  },

  currency: {
    id: 'currency',
    title: '同時變更幣別',
    subtitle: '比對兩個欄位的共同用途',
    icon: 'route',
    environment: 'demo',
    operation: {
      protocol: 'SAP',
      service: 'ERP-demo',
      name: 'Z_DEMO_ORDER',
      version: '2026.12',
      module: 'SD'
    },
    changes: [
      {
        num: '#1',
        kind: '語意變更',
        direction: '輸出',
        field: 'ORDER.AMOUNT',
        type: 'decimal',
        before: '未稅金額',
        after: '含稅金額'
      },
      {
        num: '#2',
        kind: '語意變更',
        direction: '輸出',
        field: 'ORDER.CURRENCY',
        type: 'string',
        before: 'USD',
        after: 'TWD'
      }
    ],
    stats: {
      services: 2,
      apis: 2,
      screens: 2,
      affected: 8,
      unknown: 7,
      excluded: 2
    },
    summaryText: [
      'Bloodhound 影響分析摘要',
      '環境：demo｜上游操作：ERP-demo · Z_DEMO_ORDER@2026.12',
      '變更 #1：語意變更（輸出）ORDER.AMOUNT：未稅金額 → 含稅金額',
      '變更 #2：語意變更（輸出）ORDER.CURRENCY：USD → TWD',
      '統計：服務 2、API 2、前端功能 2｜有影響 8、待確認 7、已排除 2（含 3 條多欄位共同用途）',
      '',
      '【多欄位共同用途】',
      '- billing · GET /invoices/{id}@1.4.0：發票金額與幣別同時變動，含重複課稅風險',
      '- portal · 結帳確認@3.0.0：formatMoney(invoice.total, invoice.currency)',
      '- portal · 訂單明細@3.0.0：同列顯示 order.amount 與 order.currency',
      '',
      '提醒：尚有 7 條待確認路徑，這不代表沒有影響。'
    ].join('\n'),
    paths: [
      {
        id: 'cur-billing-joint',
        verdict: 'affected',
        multiField: true,
        route: ['ERP-demo', 'orders', 'billing'],
        hopsCount: 2,
        changeRefs: ['#1 ORDER.AMOUNT', '#2 ORDER.CURRENCY'],
        endpoint: 'billing · GET /invoices/{id}@1.4.0',
        risk: '此處會再乘稅率因子，且幣別由 USD 改為 TWD，發票金額與小數位換算須一併核對。',
        reason: '群組「發票金額與幣別」同時使用 amount 與 currency，兩項變更於同一操作合流。',
        defaultOpen: true,
        hops: [
          {
            service: 'orders',
            op: 'GET /orders/{id}',
            version: '2.1.0',
            field: 'ORDER.AMOUNT / ORDER.CURRENCY',
            use: '轉傳（forward）：分別對應為 amount 與 currency。',
            file: 'OrderClient.java:2',
            excerpt: 'response.amount = data.ORDER.AMOUNT; response.currency = data.ORDER.CURRENCY;',
            context: [
              '2 | response.amount = data.ORDER.AMOUNT;',
              '3 | response.currency = data.ORDER.CURRENCY;'
            ]
          },
          {
            service: 'billing',
            op: 'GET /invoices/{id}',
            version: '1.4.0',
            field: 'amount + currency → total',
            use: '共同用途（發票金額與幣別）：以稅率因子計算 total 並保留 currency。',
            file: 'InvoiceService.java:1',
            excerpt: 'total = order.amount.multiply(taxFactor); String currency = order.currency;',
            context: [
              '1 | total = order.amount.multiply(taxFactor);',
              '2 | String currency = order.currency;'
            ]
          }
        ]
      },
      {
        id: 'cur-checkout-joint',
        verdict: 'affected',
        multiField: true,
        route: ['ERP-demo', 'orders', 'billing', 'portal'],
        hopsCount: 3,
        changeRefs: ['#1 ORDER.AMOUNT', '#2 ORDER.CURRENCY'],
        endpoint: 'portal · 結帳確認@3.0.0',
        risk: 'formatMoney 同時依賴金額與幣別格式，TWD 無小數位且來源含重複課稅風險。',
        reason: '群組「結帳金額」於同一元件中呼叫 formatMoney(invoice.total, invoice.currency)。',
        hops: [
          {
            service: 'billing',
            op: 'GET /invoices/{id}',
            version: '1.4.0',
            field: 'total + currency',
            use: '輸出發票總額與幣別供前端結帳頁使用。',
            file: 'InvoiceService.java:1',
            excerpt: 'total = order.amount.multiply(taxFactor);',
            context: [
              '1 | total = order.amount.multiply(taxFactor);',
              '2 | String currency = order.currency;'
            ]
          },
          {
            service: 'portal',
            op: '結帳確認',
            version: '3.0.0',
            field: 'total + currency',
            use: '共同用途（結帳金額）：以幣別規則格式化顯示金額。',
            file: 'Checkout.vue:1',
            excerpt: '<p>{{ formatMoney(invoice.total, invoice.currency) }}</p>',
            context: ['1 | <p>{{ formatMoney(invoice.total, invoice.currency) }}</p>']
          }
        ]
      },
      {
        id: 'cur-order-joint',
        verdict: 'affected',
        multiField: true,
        route: ['ERP-demo', 'orders', 'portal'],
        hopsCount: 2,
        changeRefs: ['#1 ORDER.AMOUNT', '#2 ORDER.CURRENCY'],
        endpoint: 'portal · 訂單明細@3.0.0',
        reason: '群組「訂單明細金額」同時顯示 order.amount 與 order.currency，前端功能計數去重仍為 2。',
        hops: [
          {
            service: 'orders',
            op: 'GET /orders/{id}',
            version: '2.1.0',
            field: 'amount + currency',
            use: '轉傳（forward）：輸出訂單金額與幣別。',
            file: 'OrderClient.java:2',
            excerpt: 'response.amount = data.ORDER.AMOUNT; response.currency = data.ORDER.CURRENCY;',
            context: [
              '2 | response.amount = data.ORDER.AMOUNT;',
              '3 | response.currency = data.ORDER.CURRENCY;'
            ]
          },
          {
            service: 'portal',
            op: '訂單明細',
            version: '3.0.0',
            field: 'amount + currency',
            use: '共同用途（訂單明細金額）：同列呈現金額與幣別。',
            file: 'OrderView.vue:1',
            excerpt: '<p>{{ order.amount }} {{ order.currency }}</p>',
            context: ['1 | <p>{{ order.amount }} {{ order.currency }}</p>']
          }
        ]
      },
      {
        id: 'cur-audit',
        verdict: 'unknown',
        route: ['ERP-demo', 'orders', 'audit'],
        hopsCount: 2,
        changeRefs: ['#1 ORDER.AMOUNT', '#2 ORDER.CURRENCY'],
        endpoint: 'audit · POST /audit@1.1.0',
        reason: '執行期動態鍵值存取，兩欄位皆無法靜態排除。',
        hops: [
          {
            service: 'audit',
            op: 'POST /audit',
            version: '1.1.0',
            field: '*',
            use: '動態讀取（unknown）：write(order.get(runtimeKey))。',
            file: 'Audit.java:1',
            excerpt: 'write(order.get(runtimeKey));',
            context: ['1 | write(order.get(runtimeKey));']
          }
        ]
      },
      {
        id: 'cur-status',
        verdict: 'excluded',
        route: ['ERP-demo', 'orders', 'status'],
        hopsCount: 2,
        changeRefs: ['#1 ORDER.AMOUNT'],
        endpoint: 'status · GET /orders/{id}/status@1.0.0',
        reason: '明確忽略未知欄位且只讀取 status，具備完整證據排除。',
        hops: [
          {
            service: 'status',
            op: 'GET /orders/{id}/status',
            version: '1.0.0',
            field: 'amount',
            use: '明確忽略（ignore · 完整證據）。',
            file: 'Status.java:1',
            excerpt: 'return parseIgnoringUnknown(order).status;',
            context: ['1 | return parseIgnoringUnknown(order).status;']
          }
        ]
      }
    ]
  },

  discount: {
    id: 'discount',
    title: '新增折扣原因',
    subtitle: '檢查回應解析相容性',
    icon: 'code',
    environment: 'demo',
    operation: {
      protocol: 'HTTP',
      service: 'orders',
      name: 'GET /orders/{id}',
      version: '2.1.0'
    },
    changes: [
      {
        num: '#1',
        kind: '新增欄位',
        direction: '輸出',
        field: 'discountReason',
        type: 'string',
        before: '無',
        after: '選填折扣原因文字'
      }
    ],
    stats: {
      services: 1,
      apis: 1,
      screens: 0,
      affected: 1,
      unknown: 3,
      excluded: 1
    },
    summaryText: [
      'Bloodhound 影響分析摘要',
      '環境：demo｜上游操作：orders · GET /orders/{id}@2.1.0',
      '變更 #1：新增欄位（輸出）discountReason',
      '統計：服務 1、API 1、前端功能 0｜有影響 1、待確認 3、已排除 1',
      '',
      '【有影響】',
      '- receipts · GET /receipts/{id}@1.0.0：啟用 FAIL_ON_UNKNOWN_PROPERTIES，新增未知欄位將造成反序列化失敗',
      '',
      '【已排除】',
      '- status · GET /orders/{id}/status@1.0.0：明確容許未知欄位',
      '',
      '提醒：尚有 3 條待確認路徑，這不代表沒有影響。'
    ].join('\n'),
    paths: [
      {
        id: 'disc-receipts',
        verdict: 'affected',
        route: ['orders', 'receipts'],
        hopsCount: 1,
        changeRefs: ['#1 discountReason'],
        endpoint: 'receipts · GET /receipts/{id}@1.0.0',
        risk: '反序列化啟用 FAIL_ON_UNKNOWN_PROPERTIES，回應出現未定義欄位會直接拋錯。',
        reason: '即使程式未顯式讀取 discountReason，嚴格解析器仍會在收到新欄位時失敗。',
        defaultOpen: true,
        hops: [
          {
            service: 'receipts',
            op: 'GET /receipts/{id}',
            version: '1.0.0',
            field: '*',
            use: '嚴格解析（strict · 完整證據）：拒絕任何未宣告之未知屬性。',
            file: 'Receipt.java:1',
            excerpt: 'mapper.enable(FAIL_ON_UNKNOWN_PROPERTIES);',
            context: [
              '1 | mapper.enable(FAIL_ON_UNKNOWN_PROPERTIES);',
              '2 | return Status.valueOf(dto.status);'
            ]
          }
        ]
      },
      {
        id: 'disc-billing',
        verdict: 'unknown',
        route: ['orders', 'billing'],
        hopsCount: 1,
        changeRefs: ['#1 discountReason'],
        endpoint: 'billing · GET /invoices/{id}@1.4.0',
        reason: '缺少解析器是否容許未知欄位的完整證據，不能直接排除。',
        hops: [
          {
            service: 'billing',
            op: 'GET /invoices/{id}',
            version: '1.4.0',
            field: '*',
            use: '缺少解析設定證據，列為待確認。',
            file: 'InvoiceService.java:1',
            excerpt: 'total = order.amount.multiply(taxFactor);',
            context: ['1 | total = order.amount.multiply(taxFactor);']
          }
        ]
      },
      {
        id: 'disc-audit',
        verdict: 'unknown',
        route: ['orders', 'audit'],
        hopsCount: 1,
        changeRefs: ['#1 discountReason'],
        endpoint: 'audit · POST /audit@1.1.0',
        reason: '使用執行期鍵值存取物件屬性，無法排除新增欄位造成的行為變化。',
        hops: [
          {
            service: 'audit',
            op: 'POST /audit',
            version: '1.1.0',
            field: '*',
            use: '動態讀取（unknown）。',
            file: 'Audit.java:1',
            excerpt: 'write(order.get(runtimeKey));',
            context: ['1 | write(order.get(runtimeKey));']
          }
        ]
      },
      {
        id: 'disc-portal',
        verdict: 'unknown',
        route: ['orders', 'portal'],
        hopsCount: 1,
        changeRefs: ['#1 discountReason'],
        endpoint: 'portal · 訂單明細@3.0.0',
        reason: '前端呼叫此 API，但缺少解析相容性聲明，維持待確認。',
        hops: [
          {
            service: 'portal',
            op: '訂單明細',
            version: '3.0.0',
            field: '*',
            use: '畫面呼叫候選，未見未知欄位處理規則。',
            file: 'OrderView.vue:1',
            excerpt: '<p>{{ order.amount }} {{ order.currency }}</p>',
            context: ['1 | <p>{{ order.amount }} {{ order.currency }}</p>']
          }
        ]
      },
      {
        id: 'disc-status',
        verdict: 'excluded',
        route: ['orders', 'status'],
        hopsCount: 1,
        changeRefs: ['#1 discountReason'],
        endpoint: 'status · GET /orders/{id}/status@1.0.0',
        reason: 'status 解析器已聲明容許未知欄位且只讀取 status，具備完整證據排除。',
        hops: [
          {
            service: 'status',
            op: 'GET /orders/{id}/status',
            version: '1.0.0',
            field: '*',
            use: '容許未知欄位（tolerant · 完整證據）。',
            file: 'Status.java:1',
            excerpt: 'return parseIgnoringUnknown(order).status;',
            context: ['1 | return parseIgnoringUnknown(order).status;']
          }
        ]
      }
    ]
  }
};

// Synthetic Architecture Explorer graph for GET /orders/{id}@2.1.0
// Note: Call direction is Caller -> Callee (opposite of field impact flow), matching DESIGN.md.
export const EXPLORE_GRAPH = {
  focusId: 'orders',
  nodes: [
    {
      id: 'portal-checkout',
      label: '結帳確認',
      service: 'portal',
      version: '3.0.0',
      protocol: 'ui',
      x: 78,
      y: 78,
      color: '#52b788',
      callers: [],
      callees: ['billing · GET /invoices/{id}'],
      note: '前端功能節點（圓角方形）。呼叫發票 API 顯示結帳總額與幣別。'
    },
    {
      id: 'portal-order',
      label: '訂單明細',
      service: 'portal',
      version: '3.0.0',
      protocol: 'ui',
      x: 118,
      y: 235,
      color: '#52b788',
      callers: [],
      callees: ['orders · GET /orders/{id}'],
      note: '前端功能節點（圓角方形）。直接顯示訂單金額、幣別與狀態按鈕。'
    },
    {
      id: 'billing',
      label: 'GET /invoices/{id}',
      service: 'billing',
      version: '1.4.0',
      protocol: 'http',
      x: 245,
      y: 78,
      color: '#63a4ff',
      callers: ['portal · 結帳確認'],
      callees: ['orders · GET /orders/{id}'],
      note: 'HTTP 服務節點（圓形）。呼叫訂單 API 並乘以稅率因子計算 total。'
    },
    {
      id: 'audit',
      label: 'POST /audit',
      service: 'audit',
      version: '1.1.0',
      protocol: 'http',
      x: 245,
      y: 162,
      color: '#f4a261',
      callers: [],
      callees: ['orders · GET /orders/{id}'],
      note: 'HTTP 服務節點（圓形）。以動態鍵值讀取訂單內容（推論邊）。'
    },
    {
      id: 'status',
      label: 'GET /orders/{id}/status',
      service: 'status',
      version: '1.0.0',
      protocol: 'http',
      x: 245,
      y: 298,
      color: '#c77dff',
      callers: [],
      callees: ['orders · GET /orders/{id}'],
      note: 'HTTP 服務節點（圓形）。僅投影 status 並容許未知欄位。'
    },
    {
      id: 'receipts',
      label: 'GET /receipts/{id}',
      service: 'receipts',
      version: '1.0.0',
      protocol: 'http',
      x: 245,
      y: 368,
      color: '#ff758f',
      callers: [],
      callees: ['orders · GET /orders/{id}'],
      note: 'HTTP 服務節點（圓形）。啟用 FAIL_ON_UNKNOWN_PROPERTIES 嚴格解析。'
    },
    {
      id: 'orders',
      label: 'GET /orders/{id}',
      service: 'orders',
      version: '2.1.0',
      protocol: 'http',
      x: 455,
      y: 215,
      color: '#ffd23f',
      focus: true,
      callers: ['billing', 'audit', 'portal · 訂單明細', 'status', 'receipts'],
      callees: ['ERP-demo · Z_DEMO_ORDER'],
      note: '目前起點（黃色 #FFD23F）。雙向深度 3 預設顯示 8 個節點、7 條關係；展開內部方法後經 OrderClient::fetch 連往 SAP RFC。',
      canAnalyze: 'discount'
    },
    {
      id: 'order-client',
      label: 'OrderClient::fetch',
      service: 'orders',
      version: '2.1.0',
      protocol: 'internal',
      internal: true,
      x: 565,
      y: 215,
      color: '#94a3c0',
      callers: ['orders · GET /orders/{id}'],
      callees: ['ERP-demo · Z_DEMO_ORDER'],
      note: '內部方法節點（僅具原始碼讀權者可見）。對應 OrderClient.java，將 SAP 欄位轉傳至 HTTP 回應。'
    },
    {
      id: 'sap-order',
      label: 'Z_DEMO_ORDER',
      service: 'ERP-demo',
      version: '2026.12',
      protocol: 'sap',
      x: 678,
      y: 215,
      color: '#e76f51',
      callers: ['orders · GET /orders/{id}'],
      callees: [],
      note: 'SAP RFC 節點（菱形，SD 模組）。提供 ORDER.AMOUNT、ORDER.CURRENCY 與 ORDER.STATUS。',
      canAnalyze: 'tax'
    }
  ],
  edges: [
    { from: 'portal-checkout', to: 'billing', kind: 'direct' },
    { from: 'billing', to: 'orders', kind: 'direct' },
    { from: 'audit', to: 'orders', kind: 'inferred' },
    { from: 'portal-order', to: 'orders', kind: 'direct' },
    { from: 'status', to: 'orders', kind: 'direct' },
    { from: 'receipts', to: 'orders', kind: 'direct' },
    { from: 'orders', to: 'sap-order', kind: 'direct', hideWhenInternal: true },
    { from: 'orders', to: 'order-client', kind: 'direct', internalOnly: true },
    { from: 'order-client', to: 'sap-order', kind: 'direct', internalOnly: true }
  ]
};
