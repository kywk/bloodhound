# Field impact analysis in Bloodhound

English | [繁體中文](../../GLOSSARY.md)

An investigation starts from one upstream operation and follows how fields are used and passed on, to find which downstream behavior may change.

## Sources and uses

### Operation

An action that a provider offers to other programs, such as an HTTP API of a service or an RFC function of an SAP system.
One operation is the unit of an investigation.

### Provider

The system that offers an **operation**. It is the upstream side of the hop.

### Consumer

A program that calls an **operation**. It can also be the **provider** of the next hop.

### Field path

Where a field sits in the input or output of an **operation**, including its structure and repeated items. The amount in an order header and the amount of each order line are two different places.

### Field use

What a program does with a field, including parsing, validating, branching, calculating, forwarding and displaying. Even if business logic never reads the field, parsing may still reject the whole response.

### UI feature

Something users can open or operate, such as order details. Several components may implement one feature together.

### Snapshot

A fixed record of a service's operations, fields, relations and **evidence** at one version.

### Build artifact

The snapshot, CodeGraph and manifest that one CI job produces for one service at one Git version. Depending on the settings, it can include source of the same version and reviewed mappings.

### Selection record

The job ID and manifest hash written after a successful import or release. It identifies which build of a service version is used. CD records the real time in effect separately.

### Deployed version

The version that really serves an environment at a given time. During a gradual rollout, a service can have several versions in effect.
The latest commit or snapshot is not necessarily live.

### Coverage gap

A part of the investigated scope that cannot be determined because a reliable record of a version, relation or **field use** is missing.

### RFC contract

The functions and parameters that an SAP system offers at one version, including the module, direction, structures and table fields.

### Architecture explorer

A way of working that looks at call relations between **operations** and inside services without assuming a change. It does not judge impact.

### Caller and callee

The two ends of a call relation. Across services, the caller is the **consumer** and the callee is the **provider**.

### Direct call

A relation that can be located at a call site in a specific version.

### Inferred relation

A relation derived from field flow, an interface implementation or a page event, or one without a call site. It needs checking.

### Internal call graph

The methods and calls that one **operation** or **UI feature** passes through inside the same service and version.

## Kinds of change

### Change case

A group of changes to the same **operation** that are assessed together. Each field can have its own old and new rules, and the changes may have extra effects when they are combined.

### Add field

Adds a **field path** that did not exist in the structure, such as a discount reason on an order line.

### Add enum value

Adds an option to the allowed values of an existing field, such as "partially shipped" for an order status.

### Meaning change

The meaning, calculation rule or condition of a field changes, even if its name and type stay the same. For example, an amount changes from excluding tax to including it.

## Basis for a verdict

### Candidate path

A chain of relations from the changed **operation** to a downstream **consumer** or **UI feature** whose **field use** still has to be checked.

### Evidence

Data that can be traced to a specific version, source location and behavior and that supports the relation or verdict of a hop.

### Affected

**Evidence** shows that the change alters the behavior of this path under specific conditions, such as a query condition, an output value or screen content. To say that a program will fail, the condition that triggers the failure and its basis must also be named.
With evidence of a call only, the real behavior still needs review.

### Forwarded only

This hop passes the changed data downstream without changing its own calculation or branching. Later hops may still have their own **field use**.

### Error risk

Behavior under specific conditions that may cause an exception, a wrong result or a breach of business rules, such as adding tax again to an amount that already includes it.

### Excluded

There is enough **evidence** that the change does not alter the behavior of this path. The exclusion covers only the versions and uses that were checked.
Finding no data is not enough to exclude a path.

### Needs review

The available **evidence** is not enough to judge how the change affects this path. For example, the field is decided at run time or a parsing rule is missing.

### AI review

An assessment of the impact, with suggested checks, based on the old and new rules of the **change case** and the **evidence** of its paths. Readers can check the assessment and the original verdicts separately.

### Knowledge enrichment

Descriptions, aliases or field notes that service maintainers add to help later retrieval. They can cover content shared by several investigations.
The service's CI manages these proposals, separately from case reviews.

## Names in both languages

The interfaces always use these names.

| English | Traditional Chinese |
|---|---|
| Impact analysis / Architecture explorer | 影響分析／架構探索 |
| Change case / Field changes | 變更案／欄位變更 |
| Upstream operation | 上游操作 |
| Impact report / Impact paths | 分析報告／影響路徑 |
| Affected / Needs review / Excluded | 有影響／待確認／已排除 |
| Meaning change / Retire operation | 語意變更／操作下架 |
| UI feature | 前端功能 |
| Source evidence / Data gaps | 來源證據／資料缺口 |
| AI review | AI 判讀 |
| Caller / Callee | 呼叫端／被呼叫端 |
| Hop | 跳 |
| Candidate version | 候選版本 |
