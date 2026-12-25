"use client";

import { auth } from "@/firebase";

/**
 * 로그인한 사용자의 Firebase ID 토큰을 붙여 fetch한다.
 * 비로그인(게스트)이면 토큰 없이 그대로 호출하며, 서버가 게스트 한도를 적용한다.
 */
export async function authedFetch(input: RequestInfo | URL, init: RequestInit = {}) {
  const headers = new Headers(init.headers);
  try {
    const token = await auth?.currentUser?.getIdToken();
    if (token) headers.set("Authorization", `Bearer ${token}`);
  } catch {
    // 토큰을 못 받으면 게스트로 호출한다.
  }
  return fetch(input, { ...init, headers });
}
