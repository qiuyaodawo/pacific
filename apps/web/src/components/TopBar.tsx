import { useState, type FormEvent } from "react";
import { Globe, Monitor, Plus, Waves } from "lucide-react";
import { Badge } from "@/components/ui/badge";
import { Button } from "@/components/ui/button";
import { Dialog } from "@/components/ui/dialog";
import { Select } from "@/components/ui/select";
import type { RetrieverInfo, RuntimeInfo, Workspace } from "@/types/pacific";

export interface TopBarProps {
  workspaces: Workspace[];
  activeWorkspaceId: string | null;
  onSelectWorkspace: (workspaceId: string) => void;
  onCreateWorkspace: (name: string, description: string | null) => Promise<void>;
  runtimes: RuntimeInfo[];
  selectedRuntime: string;
  onSelectRuntime: (runtimeId: string) => void;
  retrievers: RetrieverInfo[];
  selectedRetriever: string;
  onSelectRetriever: (retrieverId: string) => void;
  isDesktop: boolean;
}

export function TopBar({
  workspaces,
  activeWorkspaceId,
  onSelectWorkspace,
  onCreateWorkspace,
  runtimes,
  selectedRuntime,
  onSelectRuntime,
  retrievers,
  selectedRetriever,
  onSelectRetriever,
  isDesktop,
}: TopBarProps) {
  const [dialogOpen, setDialogOpen] = useState(false);
  const [name, setName] = useState("");
  const [description, setDescription] = useState("");
  const [submitting, setSubmitting] = useState(false);
  const [error, setError] = useState<string | null>(null);

  const handleCreate = async (event: FormEvent) => {
    event.preventDefault();
    const trimmed = name.trim();
    if (!trimmed) {
      setError("Workspace name is required.");
      return;
    }
    setSubmitting(true);
    setError(null);
    try {
      await onCreateWorkspace(trimmed, description.trim() || null);
      setName("");
      setDescription("");
      setDialogOpen(false);
    } catch (err) {
      setError(err instanceof Error ? err.message : "Failed to create workspace");
    } finally {
      setSubmitting(false);
    }
  };

  return (
    <header className="min-h-13 shrink-0 bg-[#FFFFFF] border-b border-[#E4E4E7] px-4 py-2 flex flex-wrap items-center justify-between gap-2.5">
      <div className="flex items-center gap-3 min-w-0">
        <div className="flex items-center gap-2 shrink-0">
          <div className="w-7 h-7 rounded-md bg-[#F0FDFA] border border-[#CCFBF1] flex items-center justify-center text-[#0F766E]">
            <Waves className="w-4 h-4" />
          </div>
          <span className="text-[18px] font-semibold tracking-tight text-[#18181B]">
            Pacific
          </span>
        </div>

        <div className="h-4 w-px bg-[#E4E4E7] shrink-0" />

        <div className="flex items-center gap-1.5">
          <Select
            aria-label="Workspace"
            value={activeWorkspaceId ?? ""}
            onChange={(e) => onSelectWorkspace(e.target.value)}
            className="min-w-[160px] max-w-[220px]"
          >
            {workspaces.length === 0 ? (
              <option value="">No workspaces</option>
            ) : (
              workspaces.map((ws) => (
                <option key={ws.id} value={ws.id}>
                  {ws.name}
                </option>
              ))
            )}
          </Select>

          <Button
            variant="outline"
            size="sm"
            onClick={() => setDialogOpen(true)}
            title="New Workspace"
          >
            <Plus className="w-3.5 h-3.5" />
            <span>New Workspace</span>
          </Button>
        </div>
      </div>

      <div className="flex items-center gap-2.5 shrink-0">
        <label className="flex items-center gap-1.5 text-xs text-[#71717A]">
          <span className="hidden sm:inline">Runtime</span>
          <Select
            aria-label="Runtime Adapter"
            value={selectedRuntime}
            onChange={(e) => onSelectRuntime(e.target.value)}
          >
            {runtimes.map((rt) => (
              <option key={rt.id} value={rt.id} disabled={!rt.available}>
                {rt.name}
                {!rt.available ? " (unavailable)" : ""}
              </option>
            ))}
          </Select>
        </label>

        <label className="flex items-center gap-1.5 text-xs text-[#71717A]">
          <span className="hidden sm:inline">Retriever</span>
          <Select
            aria-label="Retriever Strategy"
            value={selectedRetriever}
            onChange={(e) => onSelectRetriever(e.target.value)}
          >
            {retrievers.map((ret) => (
              <option key={ret.id} value={ret.id}>
                {ret.name}
              </option>
            ))}
          </Select>
        </label>

        <Badge variant={isDesktop ? "teal" : "default"}>
          {isDesktop ? (
            <>
              <Monitor className="w-3 h-3" />
              <span>Desktop</span>
            </>
          ) : (
            <>
              <Globe className="w-3 h-3" />
              <span>Web</span>
            </>
          )}
        </Badge>
      </div>

      <Dialog
        open={dialogOpen}
        onClose={() => setDialogOpen(false)}
        title="New Workspace"
        description="Group related videos, transcripts, and research sessions."
      >
        <form onSubmit={handleCreate} className="space-y-3">
          <div>
            <label className="block text-xs font-medium text-[#18181B] mb-1">
              Name
            </label>
            <input
              type="text"
              value={name}
              onChange={(e) => setName(e.target.value)}
              placeholder="e.g. Distributed Systems Lectures"
              className="w-full h-9 px-3 text-sm bg-[#FFFFFF] border border-[#E4E4E7] rounded-md focus-visible:outline-2 focus-visible:outline-[#0F766E]"
              autoFocus
            />
          </div>
          <div>
            <label className="block text-xs font-medium text-[#18181B] mb-1">
              Description (optional)
            </label>
            <textarea
              value={description}
              onChange={(e) => setDescription(e.target.value)}
              rows={2}
              placeholder="Notes on this research collection"
              className="w-full px-3 py-2 text-sm bg-[#FFFFFF] border border-[#E4E4E7] rounded-md focus-visible:outline-2 focus-visible:outline-[#0F766E]"
            />
          </div>
          {error ? <p className="text-xs text-[#B91C1C]">{error}</p> : null}
          <div className="flex justify-end gap-2 pt-1">
            <Button
              variant="outline"
              onClick={() => setDialogOpen(false)}
              disabled={submitting}
            >
              Cancel
            </Button>
            <Button type="submit" disabled={submitting}>
              {submitting ? "Creating..." : "Create"}
            </Button>
          </div>
        </form>
      </Dialog>
    </header>
  );
}
