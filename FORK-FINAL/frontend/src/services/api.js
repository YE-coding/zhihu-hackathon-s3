/**
 * FORK-FINAL Backend API Client
 * Strictly uses real backend session endpoints (/api/session/*, /api/search, /api/health).
 * Zero local decision fallback or hardcoded questions/recommendations.
 */

const API_BASE = "";

async function requestJson(url, options = {}) {
  const controller = new AbortController();
  const timeout = setTimeout(() => controller.abort(), options.timeoutMs || 12000);
  try {
    const resp = await fetch(API_BASE + url, {
      ...options,
      signal: controller.signal,
      headers: {
        "Content-Type": "application/json",
        ...(options.headers || {}),
      },
    });
    const data = await resp.json().catch(() => ({}));
    if (!resp.ok) {
      const err = new Error(data.message || `HTTP ${resp.status}`);
      err.status = resp.status;
      err.code = data.error || "API_ERROR";
      err.payload = data;
      throw err;
    }
    return data;
  } catch (err) {
    if (err.name === "AbortError") {
      const te = new Error("后端接口请求超时，请检查服务是否运行后重试");
      te.code = "SERVICE_TIMEOUT";
      throw te;
    }
    if (!err.status) {
      const ne = new Error(err.message || "无法连接后端决策服务");
      ne.code = "SERVICE_UNAVAILABLE";
      throw ne;
    }
    throw err;
  } finally {
    clearTimeout(timeout);
  }
}

export const api = {
  health: () => requestJson("/api/health"),
  catalogStats: () => requestJson("/api/catalog/stats"),
  moduleTemplates: () => requestJson("/api/module_templates"),
  search: (query, limit = 10) =>
    requestJson(`/api/search?q=${encodeURIComponent(query)}&limit=${limit}`),
  startSession: ({ mode = "explore", userProductIds = [], conservativeSkip = false, flow = "classic" } = {}) =>
    requestJson("/api/session/start", {
      method: "POST",
      body: JSON.stringify({
        mode,
        flow,
        user_product_ids: userProductIds,
        conservative_skip: conservativeSkip,
      }),
    }),
  getSession: (sessionId) => requestJson(`/api/session/${encodeURIComponent(sessionId)}`),
  zhihuTopic: (sessionId, topicId) => requestJson("/api/session/zhihu", {
    method: "POST",
    body: JSON.stringify({ session_id: sessionId, topic_id: topicId }),
  }),
  answer: ({ sessionId, nodeId, answer, revision, idempotencyKey }) =>
    requestJson("/api/session/answer", {
      method: "POST",
      body: JSON.stringify({
        session_id: sessionId,
        node_id: nodeId,
        answer,
        revision,
        idempotency_key: idempotencyKey,
      }),
    }),
  compare: ({ sessionId, comparisonId, chosen, revision }) =>
    requestJson("/api/session/compare", {
      method: "POST",
      body: JSON.stringify({
        session_id: sessionId,
        comparison_id: comparisonId,
        chosen,
        revision,
      }),
    }),
  conflict: ({ sessionId, conflictId, action, newValue = null, revision }) =>
    requestJson("/api/session/conflict", {
      method: "POST",
      body: JSON.stringify({
        session_id: sessionId,
        conflict_id: conflictId,
        action,
        new_value: newValue,
        revision,
      }),
    }),
  back: ({ sessionId, revision }) =>
    requestJson("/api/session/back", {
      method: "POST",
      body: JSON.stringify({ session_id: sessionId, revision }),
    }),
  customNote: ({ sessionId, text, requestId }) =>
    requestJson("/api/session/custom", {
      method: "POST",
      body: JSON.stringify({ session_id: sessionId, text, request_id: requestId }),
    }),
  getEvidence: (evidenceId) =>
    requestJson(`/api/evidence/${encodeURIComponent(evidenceId)}`),
};
