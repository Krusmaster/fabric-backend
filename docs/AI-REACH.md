> 2027-01-01, round COPREAD1.

# Who can ask AI about a semantic model

A new semantic model is open to AI from the start. People with only read permission can ask about it until someone turns
that off for that model. Krusgraph says so in the draft, in the dry run and after the create, and `verify_build` reads
back what the setting says. It never changes the setting.

This is behind the operator switch **`KRUSGRAPH_AI_REACH`**, off by default. Off, every answer is as before and nothing
more is read. The code is in `fabric_backend/ai_reach.py`, the tests in `tests/test_copread1_ai_reach.py`.

## What the answer says

`ai_reach` is in the answers of `semantic_model_draft` and `create_semantic_model`. It has:

| Field | What it is |
| --- | --- |
| `said` | The whole part as a few plain sentences |
| `who`, `others` | People with only read permission, and that people with write or build permission reach the model anyway |
| `where` | The surfaces the setting covers |
| `built_on_top` | A model built on this one does not take over the choice |
| `row_level_security` | It still applies, but not to people with write permission on the model |
| `personal_data` | How many of the model's columns look like personal data by name, and in which tables. Only when there are any. Names only, no value is read |
| `turn_it_off` | The clicks in Fabric, and the REST call as text for a person to run |
| `tenant` | That an administrator decides whether Copilot is there at all |

For a model that already exists the first sentence is "Unless someone has turned it off", because the dry run does not
read the setting. The card shows one line of this beside Create.

## What verify_build reads

One more read per semantic model: *Datasets - Get Dataset In Group*. It needs `Dataset.Read.All`, which `verify_build`
already uses, so no permission is added. Power BI returns the setting only to people with write permission on the model
([Get Dataset In Group](https://learn.microsoft.com/en-us/rest/api/power-bi/datasets/get-dataset-in-group), Microsoft, read
1 January 2027). For anyone else the answer says that it was not read, and where to look. The line's state never changes:
the setting is a choice, not a fault.

## Sources

All from Microsoft Learn, read 1 January 2027.

| Fact | Page |
| --- | --- |
| The setting, its name, that it is on by default, what it covers, and that it is not inherited | [Control Copilot access for semantic models](https://learn.microsoft.com/en-us/power-bi/create-reports/copilot-semantic-models#control-copilot-access-for-semantic-models) |
| Row-level security continues to apply in Copilot; Copilot in apps and on its own page ends on 15 January 2027 | [Microsoft Copilot in Power BI and Fabric](https://learn.microsoft.com/en-us/fabric/iq/connectors/copilot-power-bi-fabric) (preview) |
| A data agent needs read permission on the model, and row-level security still applies | [Share a Fabric data agent](https://learn.microsoft.com/en-us/fabric/data-science/data-agent-sharing) |
| People with write permission read every row, whatever the roles say | [Semantic model permissions and row-level security](https://learn.microsoft.com/en-us/power-bi/connect-data/service-datasets-permissions#semantic-model-permissions-and-row-level-security-rls) |
| The REST call: `copilotSettings.allowCopilotForReaders`, with `Dataset.ReadWrite.All` and write permission | [Update Dataset In Group](https://learn.microsoft.com/en-us/rest/api/power-bi/datasets/update-dataset-in-group) |

**Where the pages disagree.** The setting's page names Microsoft's remote MCP tools among what people with only read
permission reach. The page for the remote server asks for build permission
([Get started with the remote Power BI MCP server](https://learn.microsoft.com/en-us/power-bi/developer/mcp/remote-mcp-server-get-started)).
The answer follows the setting's page.
