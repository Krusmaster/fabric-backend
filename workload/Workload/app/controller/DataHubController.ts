import { DatahubCompactViewConfig, DatahubCompactViewPageConfig, DatahubHeaderDialogConfig, DatahubSelectorDialogConfig, 
    DatahubSelectorDialogResult, 
    DatahubWizardDialogConfig, 
    DatahubWizardDialogResult, 
    ExtendedItemTypeV2, 
    OnelakeExplorerConfig, 
    OneLakeExplorerPageConfig, 
    OnelakeExplorerType, 
    WorkloadClientAPI } from "@ms-fabric/workload-client";
import { Item } from "../clients/FabricPlatformTypes";

export interface ItemAndPath extends Item {
    selectedPath: string;
}

export async function callDatahubWizardOpen(    
    workloadClient: WorkloadClientAPI,
    supportedTypes: ExtendedItemTypeV2[],
    dialogSubmittButtonName: string,
    dialogDescription: string,    
    multiSelectionEnabled: boolean = false,
    showFilesFolder: boolean = true,
    workspaceNavigationEnabled: boolean = true): Promise<ItemAndPath> {

   const datahubWizardConfig: DatahubWizardDialogConfig = {
        datahubCompactViewPageConfig: {
            datahubCompactViewConfig: {
                supportedTypes: supportedTypes,
                multiSelectionEnabled: multiSelectionEnabled,
                workspaceNavigationEnabled: workspaceNavigationEnabled,
                hostDetails: {
                    experience: 'sample experience 3rd party', // Change this to reflect your team's process, e.g., "Create Shortcut for itemType" 
                    scenario: 'sample scenario 3rd party', // Adjust this to the specific action, e.g., "Select Lakehouse" 
                }
            } as DatahubCompactViewConfig
        } as DatahubCompactViewPageConfig,
        oneLakeExplorerPageConfig: {
            headerDialogConfig: {
                dialogTitle: 'Select Item',
                dialogDescription: dialogDescription,
            } as DatahubHeaderDialogConfig,
            onelakeExplorerConfig: {
                onelakeExplorerTypes: Object.values(OnelakeExplorerType),
                showFilesFolder: showFilesFolder,
            } as OnelakeExplorerConfig,
        } as OneLakeExplorerPageConfig,
        submitButtonName: dialogSubmittButtonName,
    }
 
    const result: DatahubWizardDialogResult = await workloadClient.datahub.openDatahubWizardDialog(datahubWizardConfig);
    if (!result.onelakeExplorerResult) {
        return null;
    }

    const selectedItem = result.onelakeExplorerResult;
    const { itemObjectId, workspaceObjectId } = selectedItem;
    //TODO: Update this when the type is available in the result
    const { displayName, description } = { displayName: "", description: "" };
    return {
        id: itemObjectId,
        workspaceId: workspaceObjectId,
        type: "TODO", // selectedItem.datahubItemUI.itemType, // TODO: Update this when the type is available in the result
        displayName,
        description,
        selectedPath: selectedItem.selectedPath.split('/').slice(2).join('/') // Remove the first two segments (workspace and item)
    };
}


/**
 * Calls the 'datahub.openDialog' function from the WorkloadClientAPI to open a OneLake data hub dialog to select Lakehouse item(s).
 * TODO: needs to change TypeV2
 * @param {ExtendedItemTypeV2[]} supportedTypes - The item types supported by the datahub dialog.
 * @param {string} dialogDescription - The sub-title of the datahub dialog
 * @param {boolean} multiSelectionEnabled - Whether the datahub dialog supports multi selection of datahub items
 * @param {WorkloadClientAPI} workloadClient - An instance of the WorkloadClientAPI.
 * @param {boolean} workspaceNavigationEnabled - Whether the datahub dialog supports workspace navigation bar or not.
 */
export async function callDatahubOpen(
    workloadClient: WorkloadClientAPI,
    supportedTypes: ExtendedItemTypeV2[],
    dialogDescription: string,
    multiSelectionEnabled: boolean,
    
    workspaceNavigationEnabled: boolean = true): Promise<Item> {

    const datahubConfig: DatahubSelectorDialogConfig = {
        supportedTypes: supportedTypes,
        multiSelectionEnabled: multiSelectionEnabled,
        dialogDescription: dialogDescription,
        workspaceNavigationEnabled: workspaceNavigationEnabled,
        // not in use in the regular selector, but required to be non-empty for validation
        hostDetails: {
            experience: 'sample experience 3rd party', // Change this to reflect your team's process, e.g., "Build notebook" 
            scenario: 'sample scenario 3rd party', // Adjust this to the specific action, e.g., "Select Lakehouse" 
        }
    };

    const result: DatahubSelectorDialogResult = await workloadClient.datahub.openDialog(datahubConfig);
    if (!result.selectedDatahubItem) {
        return null;
    }

    const selectedItem = result.selectedDatahubItem[0];
    if (!selectedItem) {
        return null;
    }
    const { itemObjectId, workspaceObjectId } = selectedItem;
    // Krusgraph n215: datahubItemUI is optional, and its itemType is typed `any` (Fabric's own enum, a number); the
    // item's type name is fabricItemType. Only a string is passed on as the type.
    const ui = selectedItem.datahubItemUI;
    const named = [ui?.fabricItemType, ui?.itemType].find((t) => typeof t === "string" && t.trim() !== "");
    return {
        id: itemObjectId,
        workspaceId: workspaceObjectId,
        type: named as string | undefined,
        displayName: ui?.displayName ?? "",
        description: ui?.description
    };
}
/**
 * Krusgraph MLB1: the same dialog with several items selectable and workspace navigation on (any workspace the person
 * can read), every selected item returned. callDatahubOpen above returns only the first.
 */
export async function callDatahubOpenMany(
    workloadClient: WorkloadClientAPI,
    supportedTypes: ExtendedItemTypeV2[],
    dialogDescription: string): Promise<(Item & { workspaceName?: string })[]> {
    const result: DatahubSelectorDialogResult = await workloadClient.datahub.openDialog({
        supportedTypes,
        multiSelectionEnabled: true,
        dialogDescription,
        workspaceNavigationEnabled: true,
        hostDetails: { experience: 'sample experience 3rd party', scenario: 'sample scenario 3rd party' },
    } as DatahubSelectorDialogConfig);
    return (result?.selectedDatahubItem ?? []).filter((x) => !!x).map((selectedItem) => {
        const ui = selectedItem.datahubItemUI;
        const named = [ui?.fabricItemType, ui?.itemType].find((t) => typeof t === "string" && t.trim() !== "");
        return {
            id: selectedItem.itemObjectId,
            workspaceId: selectedItem.workspaceObjectId,
            type: named as string | undefined,
            displayName: ui?.displayName ?? "",
            description: ui?.description,
            // FIX1: the workspace's name, so the engine can look there first and the editor can name it
            workspaceName: typeof ui?.workspaceName === "string" && ui.workspaceName.trim() ? ui.workspaceName : undefined,
        };
    });
}
