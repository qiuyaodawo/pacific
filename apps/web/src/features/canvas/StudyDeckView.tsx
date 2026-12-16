import { useState } from "react";
import { BookOpen, Layers, RotateCw } from "lucide-react";
import { Button } from "@/components/ui/button";
import { Tabs, TabsContent, TabsList, TabsTrigger } from "@/components/ui/tabs";
import { CitationText } from "@/features/chat/CitationText";
import { useI18n } from "@/lib/i18n";
import { cn, formatMs } from "@/lib/utils";

interface StudyNote {
  heading?: string;
  content?: string;
  timestamp_ms?: number;
  media_id?: string;
}

interface Flashcard {
  front?: string;
  question?: string;
  back?: string;
  answer?: string;
  timestamp_ms?: number;
  media_id?: string;
}

export interface StudyDeckViewProps {
  content: Record<string, unknown>;
  onSeek: (ms: number, mediaId?: string) => void;
  defaultMediaId?: string;
}

export function StudyDeckView({
  content,
  onSeek,
  defaultMediaId,
}: StudyDeckViewProps) {
  const { t } = useI18n();
  const [mode, setMode] = useState("notes");
  const [cardIndex, setCardIndex] = useState(0);
  const [flipped, setFlipped] = useState(false);

  const title =
    typeof content.title === "string" ? content.title : t("canvas.deck.defaultTitle");
  const summary = typeof content.summary === "string" ? content.summary : "";
  const notes = Array.isArray(content.notes)
    ? (content.notes as StudyNote[])
    : [];
  const cards = Array.isArray(content.flashcards)
    ? (content.flashcards as Flashcard[])
    : Array.isArray(content.quiz)
      ? (content.quiz as Flashcard[])
      : [];

  const safeIndex = cards.length > 0 ? Math.min(cardIndex, cards.length - 1) : 0;
  const activeCard = cards[safeIndex];

  return (
    <div className="space-y-4">
      <div className="space-y-1">
        <h2 className="text-[18px] font-semibold text-ink">{title}</h2>
        {summary ? <p className="text-sm text-muted">{summary}</p> : null}
      </div>

      <Tabs value={mode} onValueChange={setMode}>
        <TabsList>
          <TabsTrigger value="notes">
            <span className="inline-flex items-center gap-1.5">
              <BookOpen className="w-3.5 h-3.5" />
              <span>{t("canvas.deck.notes")} ({notes.length})</span>
            </span>
          </TabsTrigger>
          <TabsTrigger value="cards">
            <span className="inline-flex items-center gap-1.5">
              <Layers className="w-3.5 h-3.5" />
              <span>{t("canvas.deck.flashcards")} ({cards.length})</span>
            </span>
          </TabsTrigger>
        </TabsList>

        <TabsContent value="notes" className="space-y-2.5">
          {notes.length === 0 ? (
            <p className="text-xs text-muted py-4">{t("canvas.deck.noNotes")}</p>
          ) : (
            notes.map((note, idx) => (
              <div
                key={idx}
                className="bg-surface border border-border rounded-lg p-3.5 space-y-1.5"
              >
                <div className="flex items-center justify-between gap-2">
                  <h3 className="text-[13px] font-semibold text-ink">
                    {note.heading ?? `${t("canvas.deck.note")} ${idx + 1}`}
                  </h3>
                  {typeof note.timestamp_ms === "number" ? (
                    <button
                      type="button"
                      onClick={() =>
                        onSeek(note.timestamp_ms as number, note.media_id ?? defaultMediaId)
                      }
                      className="font-mono text-xs text-accent hover:underline cursor-pointer tabular-nums"
                    >
                      [{formatMs(note.timestamp_ms)}]
                    </button>
                  ) : null}
                </div>
                {note.content ? (
                  <div className="text-sm text-ink">
                    <CitationText
                      text={note.content}
                      onSeek={onSeek}
                      defaultMediaId={note.media_id ?? defaultMediaId}
                    />
                  </div>
                ) : null}
              </div>
            ))
          )}
        </TabsContent>

        <TabsContent value="cards" className="space-y-3">
          {cards.length === 0 ? (
            <p className="text-xs text-muted py-4">{t("canvas.deck.noCards")}</p>
          ) : activeCard ? (
            <div className="space-y-3">
              <div
                onClick={() => setFlipped((prev) => !prev)}
                className={cn(
                  "min-h-44 p-5 rounded-lg border cursor-pointer flex flex-col justify-between transition-colors",
                  flipped
                    ? "bg-accent-tint border-accent/40"
                    : "bg-surface border-border hover:bg-canvas",
                )}
              >
                <div className="flex items-center justify-between text-xs text-muted">
                  <span>
                    {flipped ? t("canvas.deck.answer") : t("canvas.deck.question")} ({safeIndex + 1}/{cards.length})
                  </span>
                  <span className="inline-flex items-center gap-1">
                    <RotateCw className="w-3 h-3" />
                    <span>{t("canvas.deck.clickToFlip")}</span>
                  </span>
                </div>

                <div className="text-sm font-medium text-ink py-4">
                  <CitationText
                    text={
                      flipped
                        ? (activeCard.back ?? activeCard.answer ?? "")
                        : (activeCard.front ?? activeCard.question ?? "")
                    }
                    onSeek={onSeek}
                    defaultMediaId={activeCard.media_id ?? defaultMediaId}
                  />
                </div>

                <div className="flex justify-end">
                  {typeof activeCard.timestamp_ms === "number" ? (
                    <button
                      type="button"
                      onClick={(e) => {
                        e.stopPropagation();
                        onSeek(
                          activeCard.timestamp_ms as number,
                          activeCard.media_id ?? defaultMediaId,
                        );
                      }}
                      className="font-mono text-xs text-accent hover:underline cursor-pointer tabular-nums"
                    >
                      [{formatMs(activeCard.timestamp_ms)}]
                    </button>
                  ) : null}
                </div>
              </div>

              <div className="flex items-center justify-between">
                <Button
                  variant="outline"
                  size="sm"
                  disabled={safeIndex === 0}
                  onClick={() => {
                    setFlipped(false);
                    setCardIndex((prev) => Math.max(0, prev - 1));
                  }}
                >
                  {t("canvas.deck.previous")}
                </Button>
                <Button
                  variant="outline"
                  size="sm"
                  disabled={safeIndex >= cards.length - 1}
                  onClick={() => {
                    setFlipped(false);
                    setCardIndex((prev) => Math.min(cards.length - 1, prev + 1));
                  }}
                >
                  {t("canvas.deck.next")}
                </Button>
              </div>
            </div>
          ) : null}
        </TabsContent>
      </Tabs>
    </div>
  );
}
