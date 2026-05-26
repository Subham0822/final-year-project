import { NextResponse } from "next/server";

export type ApiEnvelope<T> =
  | {
      success: true;
      data: T;
      error: null;
    }
  | {
      success: false;
      data: null;
      error: string;
    };

export function apiSuccess<T>(data: T, status = 200) {
  return NextResponse.json<ApiEnvelope<T>>({ success: true, data, error: null }, { status });
}

export function apiError(error: string, status = 500) {
  return NextResponse.json<ApiEnvelope<never>>({ success: false, data: null, error }, { status });
}
