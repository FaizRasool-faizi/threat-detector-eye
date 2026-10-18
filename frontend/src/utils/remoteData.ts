import type { ApiOutcome } from "../services/api";

export type RemoteDataState<T> =
  | { status: "loading" }
  | { status: "empty"; data: T; updatedAt: number }
  | { status: "success"; data: T; updatedAt: number }
  | { status: "error"; error: string }
  | { status: "stale"; data: T; updatedAt: number; error: string };

export function settleRemoteData<T>(
  previous: RemoteDataState<T>,
  outcome: ApiOutcome<T>,
  isEmpty: (data: T) => boolean = () => false
): RemoteDataState<T> {
  if (outcome.ok) {
    return isEmpty(outcome.data)
      ? { status: "empty", data: outcome.data, updatedAt: outcome.updatedAt }
      : { status: "success", data: outcome.data, updatedAt: outcome.updatedAt };
  }

  if (previous.status === "success" || previous.status === "empty" || previous.status === "stale") {
    return { status: "stale", data: previous.data, updatedAt: previous.updatedAt, error: outcome.error };
  }
  return { status: "error", error: outcome.error };
}

export function remoteDataValue<T>(state: RemoteDataState<T>): T | null {
  return state.status === "success" || state.status === "empty" || state.status === "stale"
    ? state.data
    : null;
}

export function mapRemoteData<T>(state: RemoteDataState<T>, map: (value: T) => T): RemoteDataState<T> {
  if (state.status === "success" || state.status === "empty" || state.status === "stale") {
    return { ...state, data: map(state.data) };
  }
  return state;
}
