import { useState } from "react";
import { BookOpen, Layers, RotateCw } from "lucide-react";
import { Button } from "@/components/ui/button";
import { Tabs, TabsContent, TabsList, TabsTrigger } from "@/components/ui/tabs";
import { CitationText } from "@/features/chat/CitationText";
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
  const [mode, setMode] = useState("notes");
  const [cardIndex, setCardIndex] = useState(0);
  const [flipped, setFlipped] = useState(false);

  const title = typeof content.title === "string" ? content.title : "Study Deck";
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
        <h2 className="text-[18px] font-semibold text-[#18181B]">{title}</h2>
        {summary ? <p className="text-sm text-[#71717A]">{summary}</p> : null}
      </div>

      <Tabs value={mode} onValueChange={setMode}>
        <TabsList>
          <TabsTrigger value="notes">
            <span className="inline-flex items-center gap-1.5">
              <BookOpen className="w-3.5 h-3.5" />
              <span>Notes ({notes.length})</span>
            </span>
          </TabsTrigger>
          <TabsTrigger value="cards">
            <span className="inline-flex items-center gap-1.5">
              <Layers className="w-3.5 h-3.5" />
              <span>Flashcards ({cards.length})</span>
            </span>
          </TabsTrigger>
        </TabsList>

        <TabsContent value="notes" className="space-y-2.5">
          {notes.length === 0 ? (
            <p className="text-xs text-[#71717A] py-4">No study notes in this deck.</p>
          ) : (
            notes.map((note, idx) => (
              <div
                key={idx}
                className="bg-[#FFFFFF] border border-[#E4E4E7] rounded-lg p-3.5 space-y-1.5"
              >
                <div className="flex items-center justify-between gap-2">
                  <h3 className="text-[13px] font-semibold text-[#18181B]">
                    {note.heading ?? `Note ${idx + 1}`}
                  </h3>
                  {typeof note.timestamp_ms === "number" ? (
                    <button
                      type="button"
                      onClick={() =>
                        onSeek(note.timestamp_ms as number, note.media_id ?? defaultMediaId)
                      }
                      className="font-mono text-xs text-[#0F766E] hover:underline cursor-pointer tabular-nums"
                    >
                      [{formatMs(note.timestamp_ms)}]
                    </button>
                  ) : null}
                </div>
                {note.content ? (
                  <div className="text-sm text-[#18181B]">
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
            <p className="text-xs text-[#71717A] py-4">No flashcards in this deck.</p>
          ) : activeCard ? (
            <div className="space-y-3">
              <div
                onClick={() => setFlipped((prev) => !prev)}
                className={cn(
                  "min-h-44 p-5 rounded-lg border cursor-pointer flex flex-col justify-between transition-colors",
                  flipped
                    ? "bg-[#F0FDFA] border-[#0F766E]/40"
                    : "bg-[#FFFFFF] border-[#E4E4E7] hover:bg-[#FAFAFA]",
                )}
              >
                <div className="flex items-center justify-between text-xs text-[#71717A]">
                  <span>
                    {flipped ? "Answer" : "Question"} ({safeIndex + 1}/{cards.length})
                  </span>
                  <span className="inline-flex items-center gap-1">
                    <RotateCw className="w-3 h-3" />
                    <span>Click to flip</span>
                  </span>
                </div>

                <div className="text-sm font-medium text-[#18181B] py-4">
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
                      className="font-mono text-xs text-[#0F766E] hover:underline cursor-pointer tabular-nums"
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
                  Previous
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
                  Next
                </Button>
              </div>
            </div>
          ) : null}
        </TabsContent>
      </Tabs>
    </div>
  );
}
