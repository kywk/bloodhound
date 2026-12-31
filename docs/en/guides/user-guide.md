# User guide

English | [繁體中文](../../guides/user-guide.md)

[Glossary](../GLOSSARY.md) · [Verdict rules](../architecture/overview.md#hop-by-hop-tracing) · [Documentation index](../../README.md)

This guide is for engineers who assess changes to API or SAP fields. You can replay the examples in [demo mode](../../../README.md#quick-start).

## Choose a feature

| What you want to know | Use |
|---|---|
| Who is affected if I change this field | Impact analysis workbench |
| Who calls this API, and what does it call | Architecture explorer |

A call relation does not mean something is affected. The architecture explorer is good for finding a starting point. The analysis report decides whether there is an impact.

## Analyze a change

1. **Choose the scope.** Select a deployment environment. By default, Bloodhound uses the versions deployed now. To look at a past time or a version that is not live yet, select **Time and versions**. You can add services and candidate versions one by one or paste a complete JSON object.
2. **Choose the upstream operation.** Press `Ctrl K` or `⌘ K`, type a service, operation or field name, and press Enter to select the first result.
3. **Describe the change.** Each card describes one field. Use **Before** and **After** to state how the rule differs, such as "amount excluding tax" and "amount including tax". A meaning change without both values results in **Needs review**. Put changes that ship together in one case so that you can see their combined effect.
4. **Submit.** Select **Run analysis**, or press `Ctrl Enter` or `⌘ Enter`.

To retire a whole operation, choose **Retire operation**. It must be its own case.

## Read a report

| Verdict | Meaning | What to do |
|---|---|---|
| Affected | Evidence shows that downstream behavior will change | Tell the service owner, and plan changes and tests from the reason and risk |
| Needs review | There is not enough evidence to decide | Ask the service maintainer to check. Do not assume it is fine |
| Excluded | There is enough evidence that it is not affected | Applies only to the versions listed in the report |

- Use the tabs to switch between **Impact paths**, **AI review** and **Changes**. The AI tab is hidden when AI is off.
- Select a number in the summary to filter that kind of path. **At risk** lists paths that may go wrong, such as charging tax twice. **Multiple fields** lists changes that must be assessed together.
- Expand a path to see the version, field, use and source of each hop. Select a source to see the code excerpt, if you have read access.
- **Data gaps** lists services or versions that could not be found. When there are gaps, having no paths does not mean there is no impact.

## Tell the people affected

Only the person who created the case can open the report link. Select **Copy summary** to get text for a ticket or message. It contains the changes, affected endpoints, risks and gaps, but no code.

## Analyze again after a change

Open the old report and select **Reuse case** to load its scope and all its changes. Every submission creates a new report, and the old report stays the same.

## Use AI review

Once an administrator turns it on, you can choose a review method before you submit. AI explains the possible impact and suggests checks. It does not change verdicts. The review runs in the background, so you can leave and come back later with the report link.

| Status | Meaning |
|---|---|
| Queued, Reviewing | The page updates by itself |
| Review complete | The cited evidence was confirmed to belong to this case |
| No evidence to cite | The case had no evidence to send, so nothing was sent |
| Not confirmed | It is unclear whether the other side received the request. The system does not send it again. Contact an administrator |
| Review failed, Invalid result, Rejected by agent, Canceled | There is no usable review. The original verdicts still apply |
| Access or settings changed | Access or channel settings changed during the review. Create a new case |

## Explore calls

1. Press `Ctrl K` or `⌘ K` to search for an operation, and press Enter to open it.
2. Switch between **Callers**, **Both** and **Callees**, and adjust the depth.
3. On the graph, drag to rotate, scroll to zoom and double-click to use a node as the start. **List** shows the same content. Phones show only the list.
4. If you have source access, you can select **Expand internal methods**.
5. Select **Create change case** to take the current operation and version to the workbench.

A solid line is a direct call with a known call site. A dashed line is inferred and needs checking. You can share the copied link. Others see only what they may read.

## Switch theme and language

In the menu at the top right of the workbench, choose **System**, **Light** or **Dark**. The choice is remembered in this browser. Without one, the page follows the system. The architecture explorer is always dark.

The same menu offers **繁體中文** and **English** for the workbench, the architecture explorer and the sign-in page. Switching keeps anything you have not submitted. Verdict reasons, risks, field uses, data gaps and server errors switch too. Change case content, contract notes, AI reviews and older reports keep their original text. **Copy summary** and the copied list text use the current interface language.

## Common questions

| Question | Answer |
|---|---|
| I cannot find the operation to analyze | Clear the search and filters. If it is still missing, the service may not be indexed yet or you may not have read access. Contact an administrator. |
| An old report does not open | Your read access, the index or the contract differs from when the case was created. Create a new case. |
| I see **Company sign-in** | Sign in to your company site first, then select **Verify again**. |
| A colleague cannot open my report | This is expected. Use **Copy summary** instead. |
| Almost every result needs review | Evidence of how fields are used is usually missing. Ask the service maintainer to add [reviewed mappings](../../../adapters/README.md#optional-evidencejson). |
