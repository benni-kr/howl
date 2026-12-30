import React, { useEffect, useState } from "react";
import { fetchIssues, submitIssue, updateIssue, deleteIssue, Issue } from "../api/api";
import { useSession } from "../api/session";
import { IssuesTable } from "../components/issues-page/IssuesTable";
import { IssueModal } from "../components/issues-page/IssueModal";
import { EmptyState } from "../components/issues-page/EmptyState";
import { OnboardingTooltip } from "../components/ui/OnboardingTooltip";
import "./IssuesPage.css";

const IssuesPage: React.FC = () => {
  const session = useSession();
  if (session?.actor.role === "evaluator") return <p>Issues are unavailable to evaluators.</p>;
  return <IssuesList key={session?.token} admin={session?.actor.role === "admin"} />;
};

function IssuesList({ admin }: { admin: boolean }) {
  const [issues, setIssues] = useState<Issue[]>([]);
  const [loading, setLoading] = useState(true);
  const [error, setError] = useState<string | null>(null);
  const [revision, setRevision] = useState(0);
  const [dialog, setDialog] = useState<{ issue: Issue | null } | null>(null);

  useEffect(() => {
    let current = true;
    fetchIssues()
      .then((data) => {
        if (current) setIssues(data);
      })
      .catch((err) => {
        if (current) setError(err instanceof Error ? err.message : "Failed to load issues.");
      })
      .finally(() => {
        if (current) setLoading(false);
      });
    return () => {
      current = false;
    };
  }, [revision]);

  const retry = () => {
    setLoading(true);
    setError(null);
    setRevision((value) => value + 1);
  };

  const handleModalSubmit = async (data: Partial<Issue>) => {
    if (dialog?.issue) {
      const updated = await updateIssue(dialog.issue.id, data);
      setIssues((previous) => previous.map((issue) => (issue.id === updated.id ? updated : issue)));
    } else {
      const created = await submitIssue(
        data.type as string,
        data.description as string,
        data.influenced_runs as string | null,
      );
      setIssues((previous) => [created, ...previous]);
    }
    setDialog(null);
  };

  const handleDelete = async (id: number) => {
    await deleteIssue(id);
    setIssues((previous) => previous.filter((issue) => issue.id !== id));
    setDialog(null);
  };

  const openCreateModal = () => setDialog({ issue: null });
  const openEditModal = (issue: Issue) => setDialog({ issue });

  const sortedIssues = [...issues].sort((a, b) => {
    const statusOrder: Record<string, number> = { open: 1, in_progress: 2, closed: 3 };
    const orderA = statusOrder[a.status] || 4;
    const orderB = statusOrder[b.status] || 4;
    if (orderA !== orderB) {
      return orderA - orderB;
    }
    return new Date(b.created_at).getTime() - new Date(a.created_at).getTime();
  });

  return (
    <div className="issues-page">
      <div className="issues-header">
        <div style={{ flex: 1 }}></div>
        {!loading && !error && issues.length > 0 && (
          <OnboardingTooltip
            tutorialKey="hasSeenFeatureRequest"
            position="bottom"
            content="💡 Tip: You can also use this page to submit feature requests!"
          >
            <button className="btn primary" onClick={openCreateModal}>
              Report Issue
            </button>
          </OnboardingTooltip>
        )}
      </div>

      <div className="issues-content">
        {loading ? (
          <div className="loading">Loading issues...</div>
        ) : error ? (
          <div className="error-message" role="alert">
            <p>{error}</p>
            <button className="btn secondary" onClick={retry}>
              Retry
            </button>
          </div>
        ) : issues.length === 0 ? (
          <EmptyState onReport={openCreateModal} />
        ) : (
          <IssuesTable issues={sortedIssues} onRowClick={openEditModal} />
        )}
      </div>

      {dialog && (
        <IssueModal
          onClose={() => setDialog(null)}
          onSubmit={handleModalSubmit}
          onDelete={admin ? handleDelete : undefined}
          initialData={dialog.issue}
        />
      )}
    </div>
  );
}

export default IssuesPage;
