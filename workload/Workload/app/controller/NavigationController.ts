// --- Navigation API

import { WorkloadClientAPI, BeforeNavigateAwayData, BeforeNavigateAwayResult, AfterNavigateAwayData, OpenBrowserTabParams } from "@ms-fabric/workload-client";
import { Item } from "../clients/FabricPlatformTypes";

/**
 * Calls the 'navigation.navigate' function from the WorkloadClientAPI to navigate to a target (host or workload) and path.
 *
 * @param {T} target - The target location to navigate to ('host' or 'workload').
 * @param {string} path - The path or route to navigate to.
 * @param {WorkloadClientAPI} workloadClient - An instance of the WorkloadClientAPI.
 */
export async function callNavigationNavigate<T extends 'host' | 'workload'>(
    workloadClient: WorkloadClientAPI,
    target: T,
    path: string) {

    await workloadClient.navigation.navigate(target, { path });
}

/**
 * Helper function to navigate to a specific item based on its type and ID.
 * This function uses the `callNavigationNavigate` method to construct the correct URL based on the item type.
 * @param workloadClient The WorkloadClientAPI instance
 * @param item The item to navigate to
 */
export async function navigateToItem(workloadClient: WorkloadClientAPI, item: Item) {
    const path = getFrontendPath(item.type, item.workspaceId, item.id);
    if (path) {
        await callNavigationNavigate(workloadClient, "host", path);
    } else {
        // Fallback for unrecognized item types
        await callNavigationNavigate(workloadClient, "host", `/groups/${item.workspaceId}/${item.type}/${item.id}`);
    }
}

/** * Navigates to a specific workspace using the WorkloadClientAPI.
 *
 * @param {WorkloadClientAPI} workloadClient - An instance of the WorkloadClientAPI.
 * @param {string} workspaceId - The ID of the workspace to navigate to.
 */
export async function navigateToWorkspace(workloadClient: WorkloadClientAPI, workspaceId: string) {
    await callNavigationNavigate(workloadClient, "host", `/groups/${workspaceId}`);
}

/**
 * Calls the 'navigation.onBeforeNavigateAway' function from the WorkloadClientAPI
 * to register a callback preventing navigation to a specific URL.
 *
 * @param {WorkloadClientAPI} workloadClient - An instance of the WorkloadClientAPI.
 */
export async function callNavigationBeforeNavigateAway(workloadClient: WorkloadClientAPI) {
    // Define a callback function to prevent navigation to URLs containing 'forbidden-url'
    const callback: (event: BeforeNavigateAwayData) => Promise<BeforeNavigateAwayResult> =
        async (event: BeforeNavigateAwayData): Promise<BeforeNavigateAwayResult> => {
            // Return a result indicating whether the navigation can proceed
            return { canLeave: !event.nextUrl?.includes("forbidden-url") };
        };

    // Register the callback using the 'navigation.onBeforeNavigateAway' function
    await workloadClient.navigation.onBeforeNavigateAway(callback);
}

/**
 * Registers a callback to trigger after navigating away from page
 * using the 'navigation.onAfterNavigateAway' function.
 *
 * @param {(event: AfterNavigateAwayData) => Promise<void>} callback - A call back function that executes after navigation away.
 * @param {WorkloadClientAPI} workloadClient - An instance of the WorkloadClientAPI.
 */
export async function callNavigationAfterNavigateAway(
    workloadClient: WorkloadClientAPI,
    callback: (event: AfterNavigateAwayData) => Promise<void>,
    ) {
    // Register the callback using the 'navigation.onAfterNavigateAway' function
    await workloadClient.navigation.onAfterNavigateAway(callback);
}

/**
 * Calls the 'navigation.openBrowserTab' function from the WorkloadClientAPI to navigate to a url in a new tab.
 *
 * @param {string} path - The path or route to navigate to.
 * @param {WorkloadClientAPI} workloadClient - An instance of the WorkloadClientAPI.
 */
export async function callNavigationOpenInNewBrowserTab(
    workloadClient: WorkloadClientAPI,
    path: string,
    ) {
    try {
        var params: OpenBrowserTabParams = {
            url: path,
            queryParams: {
                key1: "value1",
            }
        }
        await workloadClient.navigation.openBrowserTab(params);
    } catch (err) {
        console.error(err);
    }
}


/**
 * FabricItemMappingDictionary
 * 
 * This dictionary maps Fabric item types to their frontend paths and icons.
 * It can be used for navigation, UI rendering, and other item-specific operations.
 */

interface FabricItemMapping {
  /**
   * The frontend path pattern where {workspaceId} and {itemId} will be replaced with actual values
   */
  frontendTypePath: string;
  
  apiType: string;

  /** Krusgraph (W2): what follows the item id in the portal's address ("/details" for a semantic model) */
  suffix?: string;
}

/**
 * Krusgraph (W2): the portal addresses the founder copied from his workspace's item list on 23 November 2026, the source of the
 * entries below marked "verified 23 Nov 2026" (a data agent opened /dataagents/<id>, Fabric's 404 page, before):
 *   Data agent /groups/{ws}/aiskills/{id}; Notebook /groups/{ws}/synapsenotebooks/{id}; Semantic model
 *   /groups/{ws}/datasets/{id}/details; Pipeline /groups/{ws}/pipelines/{id}; Lakehouse /groups/{ws}/lakehouses/{id};
 *   SQL analytics endpoint /groups/{ws}/sqlanalyticsendpoints/{id}; Krusgraph item /groups/{ws}/Org.Krusgraph.Model/{id}.
 * The engine keeps the same table (fabric_backend/mcp_apps_build.py TYPE_PATHS).
 */
export const VERIFIED_PATHS_SOURCE = "the founder's workspace list, 23 Nov 2026";

/**
 * Dictionary mapping Fabric item types to their frontend paths and icons
 */
const FabricItemMappings: Record<string, FabricItemMapping> = {
  // Core Fabric items
  "ApacheAirflowJob": {
    frontendTypePath: "apacheairflowprojects",
    apiType: "ApacheAirflowJob"
  },
  "CopyJob": {
    frontendTypePath: "copyjobs",
    apiType: "CopyJob"
  },
  "Dashboard": {
    frontendTypePath: "dashboards",
    apiType: "Dashboard"
  },
  "Dataflow": {
    frontendTypePath: "dataflows-gen2",
    apiType: "Dataflow"
  },
  "Datamart": {
    frontendTypePath: "",
    apiType: "Datamart"
  },
  "DataPipeline": {
    frontendTypePath: "pipelines",          // Krusgraph (W2): verified 23 Nov 2026
    apiType: "DataPipeline"
  },
  "DigitalTwinBuilder": {
    frontendTypePath: "",
    apiType: "DigitalTwinBuilder"
  },
  "DigitalTwinBuilderFlow": {
    frontendTypePath: "",
    apiType: "DigitalTwinBuilderFlow"
  },
  "Environment": {
    frontendTypePath: "synapseenvironments",
    apiType: "Environment"
  },
  "Eventhouse": {
    frontendTypePath: "eventhouses",
    apiType: "Eventhouse"
  },
  "Eventstream": {
    frontendTypePath: "eventstreams",
    apiType: "Eventstream"
  },
  "GraphQLApi": {
    frontendTypePath: "graphql",
    apiType: "GraphQLApi"
  },
  "KQLDashboard": {
    frontendTypePath: "kustodashboards",
    apiType: "KQLDashboard"
  },
  "KQLDatabase": {
    frontendTypePath: "kqldatabases",
    apiType: "KQLDatabase"
  },
  "KQLQueryset": {
    frontendTypePath: "queryworkbenches",
    apiType: "KQLQueryset"
  },
  "Lakehouse": {
    frontendTypePath: "lakehouses",         // Krusgraph (W2): verified 23 Nov 2026
    apiType: "Lakehouse"
  },
  "MirroredAzureDatabricksCatalog": {
    frontendTypePath: "mirroredazuredatabrickscatalogs",
    apiType: "MirroredAzureDatabricksCatalog"
  },
  "MirroredDatabase": {
    frontendTypePath: "mirroreddatabases",
    apiType: "MirroredDatabase"
  },
  "MirroredWarehouse": {
    frontendTypePath: "mirroredwarehouses",
    apiType: "MirroredWarehouse"
  },
  "MLExperiment": {
    frontendTypePath: "mlexperiments",
    apiType: "MLExperiment"
  },
  "MLModel": {
    frontendTypePath: "mlmodels",
    apiType: "MLModel"
  },
  "MountedDataFactory": {
    frontendTypePath: "",
    apiType: "MountedDataFactory"
  },
  // Krusgraph (W2): verified 23 Nov 2026 (VERIFIED_PATHS_SOURCE); without this entry the fallback made "/dataagents/"
  "DataAgent": {
    frontendTypePath: "aiskills",
    apiType: "DataAgent"
  },
  "Notebook": {
    frontendTypePath: "synapsenotebooks",   // Krusgraph (W2): verified 23 Nov 2026
    apiType: "Notebook"
  },
  // Krusgraph (n225): the Fabric IQ ontology (preview). Learn, "Use Ontology MCP Server" (ms.date 2026-04-14, read on
  // 12 November 2026): the item's browser address is https://app.fabric.microsoft.com/groups/<workspace-ID>/ontologies/<ontology-item-ID>.
  // Without this entry the fallback made "/ontologys/", which Fabric answers with its error page.
  "Ontology": {
    frontendTypePath: "ontologies",
    apiType: "Ontology"
  },
  "PaginatedReport": {
    frontendTypePath: "datasets",
    apiType: "PaginatedReport"
  },
  "Reflex": {
    frontendTypePath: "reflexes",
    apiType: "Reflex"
  },
  "Report": {
    frontendTypePath: "reports",
    apiType: "Report"
  },
  // Krusgraph (W2): verified 23 Nov 2026 (VERIFIED_PATHS_SOURCE): /datasets/<id>/details; "semanticmodels" was the kit's
  "SemanticModel": {
    frontendTypePath: "datasets",
    apiType: "SemanticModel",
    suffix: "/details"
  },
  "SparkJobDefinition": {
    frontendTypePath: "sparkjobdefinitions",
    apiType: "SparkJobDefinition"
  },
  "SQLDatabase": {
    frontendTypePath: "sqldatabases",
    apiType: "SQLDatabase"
  },
  // Krusgraph (W2): verified 23 Nov 2026 (VERIFIED_PATHS_SOURCE); "lakewarehouses" was the kit's
  "SQLEndpoint": {
    frontendTypePath: "sqlanalyticsendpoints",
    apiType: "SQLEndpoint"
  },
  "VariableLibrary": {
    frontendTypePath: "variable-libraries",
    apiType: "VariableLibrary"
  },
  "Warehouse": {
    frontendTypePath: "warehouses",
    apiType: "Warehouse"
  },
  "WarehouseSnapshot": {
    frontendTypePath: "",
    apiType: "WarehouseSnapshot"
  }
};

/**
 * Gets the frontend path for a specific item type and replaces placeholders with actual values
 * 
 * @param itemType The type of item
 * @param workspaceId The workspace ID
 * @param itemId The item ID
 * @returns The complete frontend path or undefined if the item type is not recognized
 */
export function getFrontendPath(itemType: string, workspaceId: string, itemId: string): string | undefined {
  const mapping = FabricItemMappings[itemType];
  let frontendPath = mapping?.frontendTypePath;
  if(!frontendPath) {
    // Krusgraph (W2): a workload's own item type (Org.Krusgraph.Model) is its own path segment, as it is
    // (verified 23 Nov 2026: /groups/{ws}/Org.Krusgraph.Model/{id}); other unknown types keep the kit's guess
    frontendPath = itemType.includes(".") ? itemType : itemType.toLowerCase() + "s";
  }
  return `/groups/${workspaceId}/${frontendPath}/${itemId}${mapping?.suffix ?? ""}`
}

/** Krusgraph (W2): whether the item type has an entry of its own in the mapping (not the fallback's guess). */
export function hasExplicitPath(itemType: string): boolean {
  return !!FabricItemMappings[itemType]?.frontendTypePath || itemType.includes(".");
}