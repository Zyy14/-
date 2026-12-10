import { useState } from "react";
import { useModuleWorkspace } from "../hooks/useModuleWorkspace";
import type {
  MaterialStats,
  ModuleKey,
  RecordItem,
  RegistrationStats,
} from "../types";
import { DataTableSection } from "./DataTableSection";
import { PageHeader } from "./PageHeader";
import { RecordDrawer } from "./RecordDrawer";
import { TableSkeleton } from "./Skeleton";
import {
  MaterialStatusOverview,
  QueryErrorPanel,
  RegistrationOverview,
} from "./StatsPanels";

interface ModuleWorkspaceProps {
  module: ModuleKey;
  fallbackTitle: string;
  fallbackSubtitle: string;
}

export function ModuleWorkspace({
  module,
  fallbackTitle,
  fallbackSubtitle,
}: ModuleWorkspaceProps) {
  const workspace = useModuleWorkspace(module);
  const [selectedRecord, setSelectedRecord] = useState<RecordItem | null>(null);
  const { meta, data } = workspace;

  return (
    <div className="page">
      <PageHeader
        meta={meta}
        fallbackTitle={fallbackTitle}
        fallbackSubtitle={fallbackSubtitle}
        isSyncing={workspace.isSyncing}
        onSync={workspace.sync}
      />
      <div className="page-rule" aria-hidden="true" />

      {workspace.metaError && !meta ? (
        <div className="page-error">
          <QueryErrorPanel
            message={workspace.metaError}
            onRetry={workspace.refresh}
          />
        </div>
      ) : (
        <>
          {module === "materials" ? (
            <MaterialStatusOverview
              stats={data ? (data.stats as MaterialStats) : null}
              loading={!data}
              selectedStatuses={workspace.selectedStatuses}
              onToggleStatus={workspace.toggleStatus}
            />
          ) : (
            <RegistrationOverview
              stats={data ? (data.stats as RegistrationStats) : null}
              loading={!data}
              selectedCategory={workspace.registrationCategory}
              onToggleCategory={workspace.toggleRegistrationCategory}
            />
          )}

          {meta ? (
            <DataTableSection
              meta={meta}
              data={data}
              workspace={workspace}
              onOpenRecord={setSelectedRecord}
            />
          ) : (
            <div className="table-card">
              <TableSkeleton columns={8} />
            </div>
          )}
        </>
      )}

      <footer className="page-footer">
        <span>ATLAS / OPERATIONS CONSOLE</span>
        <span>Data synced from Feishu Base</span>
      </footer>

      {selectedRecord && meta ? (
        <RecordDrawer
          meta={meta}
          record={selectedRecord}
          onClose={() => setSelectedRecord(null)}
        />
      ) : null}
    </div>
  );
}
