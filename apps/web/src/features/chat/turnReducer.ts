import type { ToolCallEntry } from "@/features/chat/ToolCallCard";
import type {
  ClaimVerifiedPayload,
  FrameInspectedPayload,
  PlanUpdatedPayload,
  RouteDecidedPayload,
} from "@/types/pacific";

export interface StoredTurnEvent {
  event_type?: string;
  payload?: Record<string, unknown>;
}

export interface TurnProjection {
  route: RouteDecidedPayload | null;
  plan: PlanUpdatedPayload | null;
  toolCalls: ToolCallEntry[];
  inspections: FrameInspectedPayload[];
  claimReport: ClaimVerifiedPayload | null;
  assistantText: string;
  error: string | null;
}

export interface LiveTurnState {
  streaming: boolean;
  events: StoredTurnEvent[];
  projection: TurnProjection;
}

export const EMPTY_TURN_PROJECTION: TurnProjection = {
  route: null,
  plan: null,
  toolCalls: [],
  inspections: [],
  claimReport: null,
  assistantText: "",
  error: null,
};

export const INITIAL_LIVE_TURN: LiveTurnState = {
  streaming: false,
  events: [],
  projection: EMPTY_TURN_PROJECTION,
};

/**
 * Pure event-sourcing reducer for a single assistant turn.
 * Shared by both live SSE streaming (App.tsx) and persisted history replay (ChatPane.tsx)
 * so live and reloaded views are guaranteed to stay structurally identical.
 */
export function applyTurnEvent(
  state: TurnProjection,
  event: StoredTurnEvent,
): TurnProjection {
  const type = event?.event_type;
  const payload = event?.payload;
  if (!type || !payload) {
    return state;
  }

  switch (type) {
    case "route_decided":
      return {
        ...state,
        route: payload as unknown as RouteDecidedPayload,
      };
    case "plan_updated":
      return {
        ...state,
        plan: payload as unknown as PlanUpdatedPayload,
      };
    case "tool_call": {
      const callId = String(payload.call_id ?? "");
      const tool = String(payload.tool ?? "");
      const args = (payload.args as Record<string, unknown>) ?? {};
      return {
        ...state,
        toolCalls: [...state.toolCalls, { call_id: callId, tool, args }],
      };
    }
    case "tool_result": {
      const callId = String(payload.call_id ?? "");
      const summary = String(payload.summary ?? "");
      return {
        ...state,
        toolCalls: state.toolCalls.map((tc) =>
          tc.call_id === callId ? { ...tc, summary } : tc,
        ),
      };
    }
    case "frame_inspected":
      return {
        ...state,
        inspections: [
          ...state.inspections,
          payload as unknown as FrameInspectedPayload,
        ],
      };
    case "claim_verified":
      return {
        ...state,
        claimReport: payload as unknown as ClaimVerifiedPayload,
      };
    case "text_delta":
      return {
        ...state,
        assistantText: state.assistantText + String(payload.delta ?? ""),
      };
    case "error":
      return {
        ...state,
        error: String(payload.message ?? "Unknown error"),
      };
    default:
      return state;
  }
}

export function reduceTurnEvents(
  events: readonly StoredTurnEvent[] | undefined,
  fallbackText?: string,
): TurnProjection {
  let state: TurnProjection = EMPTY_TURN_PROJECTION;
  if (Array.isArray(events)) {
    for (const ev of events) {
      state = applyTurnEvent(state, ev);
    }
  }
  if (!state.assistantText && fallbackText) {
    state = { ...state, assistantText: fallbackText };
  }
  return state;
}

export function hasTurnProjectionContent(projection: TurnProjection): boolean {
  return (
    projection.route !== null ||
    projection.plan !== null ||
    projection.toolCalls.length > 0 ||
    projection.inspections.length > 0 ||
    projection.claimReport !== null ||
    projection.assistantText.length > 0 ||
    projection.error !== null
  );
}
