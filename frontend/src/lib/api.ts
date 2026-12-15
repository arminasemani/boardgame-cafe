import { getToken, clearAuth } from './auth';

function getBaseUrl(): string {
  const envUrl = (process.env.NEXT_PUBLIC_API_URL || '').trim().replace(/\/+$/, '');
  if (!envUrl) {
    return '/api/v1';
  }
  // If NEXT_PUBLIC_API_URL is set to localhost / 127.0.0.1, a PC browser on the host machine works,
  // but a mobile phone on LAN (e.g. 192.168.x.x) or Cloudflare tunnel would fail trying to reach
  // its own phone localhost! Automatically route mobile/remote clients through '/api/v1'.
  if (typeof window !== 'undefined') {
    const isEnvLocal = /^https?:\/\/(localhost|127\.0\.0\.1|0\.0\.0\.0)(:\d+)?(\/|$)/i.test(envUrl);
    const currentHost = window.location.hostname;
    const isClientLocal = currentHost === 'localhost' || currentHost === '127.0.0.1';
    if (isEnvLocal && !isClientLocal) {
      return '/api/v1';
    }
  }
  return envUrl.endsWith('/api/v1') ? envUrl : `${envUrl}/api/v1`;
}

const BASE_URL = getBaseUrl();

interface RequestOptions extends RequestInit {
  requiresAuth?: boolean;
  /** Short-lived GET cache window. 0 disables reading/writing the cache. */
  cacheTtlMs?: number;
}

const DEFAULT_GET_CACHE_TTL_MS = 2000;
const getResponseCache = new Map<string, { at: number; data: unknown }>();
const inFlightGets = new Map<string, Promise<unknown>>();
let cacheGeneration = 0;

/** Drop cached GET responses after a mutation so the next read is fresh. */
function clearGetResponseCache(): void {
  cacheGeneration += 1;
  getResponseCache.clear();
  inFlightGets.clear();
}

async function request<T>(endpoint: string, options: RequestOptions = {}): Promise<T> {
  const { requiresAuth = true, headers = {}, cacheTtlMs = DEFAULT_GET_CACHE_TTL_MS, ...rest } = options;
  const token = getToken();
  const requestGeneration = cacheGeneration;

  const reqHeaders: Record<string, string> = {
    'Content-Type': 'application/json',
    ...(headers as Record<string, string>),
  };

  if (requiresAuth && token) {
    reqHeaders['Authorization'] = `Bearer ${token}`;
  }

  const resolvedBase = getBaseUrl();
  const url = `${resolvedBase}${endpoint}`;
  const method = (rest.method || 'GET').toUpperCase();
  const isGet = method === 'GET';
  const cacheKey = isGet ? `${url}|${requiresAuth ? token || '' : 'anon'}` : '';

  if (isGet && cacheTtlMs > 0) {
    const cached = getResponseCache.get(cacheKey);
    if (cached && Date.now() - cached.at < cacheTtlMs) {
      return cached.data as T;
    }
  }
  if (isGet) {
    const pending = inFlightGets.get(cacheKey);
    if (pending) {
      return pending as Promise<T>;
    }
  }

  const perform = async (): Promise<T> => {
    let response: Response;
    try {
      response = await fetch(url, {
        headers: reqHeaders,
        ...rest,
      });
      // If Next.js proxy returns 502/504 on HTTP LAN when accessed from mobile phone, try direct LAN port 8000
      if (
        (response.status === 502 || response.status === 504) &&
        typeof window !== 'undefined' &&
        resolvedBase === '/api/v1' &&
        window.location.protocol === 'http:' &&
        window.location.hostname !== 'localhost' &&
        window.location.hostname !== '127.0.0.1'
      ) {
        response = await fetch(`http://${window.location.hostname}:8000/api/v1${endpoint}`, {
          headers: reqHeaders,
          ...rest,
        });
      }
    } catch (networkErr) {
      // Fallback for mobile phones on Wi-Fi LAN if relative proxy or localhost failed
      if (
        typeof window !== 'undefined' &&
        window.location.protocol === 'http:' &&
        window.location.hostname !== 'localhost' &&
        window.location.hostname !== '127.0.0.1'
      ) {
        response = await fetch(`http://${window.location.hostname}:8000/api/v1${endpoint}`, {
          headers: reqHeaders,
          ...rest,
        });
      } else {
        throw new Error('عدم برقراری ارتباط با سرور. لطفاً اتصال شبکه موبایل یا وای‌فای خود را بررسی نمایید.');
      }
    }

    if (response.status === 401) {
      const isLoginRequest = endpoint.startsWith('/auth/login') || endpoint.startsWith('/pos/auth/login');
      if (
        requiresAuth &&
        !isLoginRequest &&
        typeof window !== 'undefined' &&
        !window.location.pathname.includes('/login')
      ) {
        clearAuth();
        window.location.href = '/login';
        throw new Error('نشست شما منقضی شده است. لطفاً مجدداً وارد شوید.');
      }
      // Login / unauthenticated 401s fall through to normal error parsing so the
      // server's credential message (e.g. wrong password) is surfaced.
    }

    if (!response.ok) {
      let errorDetail = 'خطایی در برقراری ارتباط با سرور رخ داد';
      try {
        const errJson = await response.json();
        if (response.status === 403 && errJson?.code === 'LICENSE_INVALID' && typeof window !== 'undefined') {
          try {
            window.dispatchEvent(new Event('license_invalid'));
          } catch {
            // Ignored
          }
        }
        if (errJson.detail) {
          if (typeof errJson.detail === 'string') {
            errorDetail = errJson.detail;
          } else if (Array.isArray(errJson.detail)) {
            errorDetail = errJson.detail.map((e: any) => e.msg || e.message).join('، ');
          }
        }
      } catch {
        // Ignored if not json
      }
      throw new Error(errorDetail);
    }

    if (response.status === 204) {
      return {} as T;
    }

    return response.json();
  };

  if (!isGet) {
    const result = await perform();
    clearGetResponseCache();
    return result;
  }

  const promise = perform()
    .then((data) => {
      if (cacheTtlMs > 0 && requestGeneration === cacheGeneration) {
        if (getResponseCache.size > 100) {
          const now = Date.now();
          getResponseCache.forEach((entry, key) => {
            if (now - entry.at >= cacheTtlMs) getResponseCache.delete(key);
          });
          if (getResponseCache.size > 200) getResponseCache.clear();
        }
        getResponseCache.set(cacheKey, { at: Date.now(), data });
      }
      return data;
    })
    .finally(() => {
      if (inFlightGets.get(cacheKey) === promise) {
        inFlightGets.delete(cacheKey);
      }
    });
  inFlightGets.set(cacheKey, promise);
  return promise;
}

export const api = {
  auth: {
    login: (credentialsOrUsername: string | { username: string; password?: string }, password?: string) => {
      let bodyData: { username: string; password?: string };
      if (typeof credentialsOrUsername === 'string') {
        bodyData = { username: credentialsOrUsername, password };
      } else {
        bodyData = credentialsOrUsername;
      }
      return request<any>('/auth/login', {
        method: 'POST',
        body: JSON.stringify(bodyData),
        requiresAuth: false,
      });
    },
    me: () => request<any>('/auth/me'),
  },

  users: {
    list: (activeOnly?: boolean) => request<any[]>(`/users${activeOnly ? '?active_only=true' : ''}`),
    create: (data: any) => request<any>('/users', { method: 'POST', body: JSON.stringify(data) }),
    update: (id: number, data: any) => request<any>(`/users/${id}`, { method: 'PUT', body: JSON.stringify(data) }),
    delete: (id: number) => request<any>(`/users/${id}`, { method: 'DELETE' }),
  },

  tables: {
    list: (params?: { status?: string }) => {
      const q = new URLSearchParams();
      if (params) {
        Object.entries(params).forEach(([k, v]) => {
          if (v !== undefined && v !== null && v !== '') {
            q.append(k, String(v));
          }
        });
      }
      const qs = q.toString();
      return request<any[]>(`/tables${qs ? `?${qs}` : ''}`);
    },
    getVisual: () => request<any[]>('/tables/visual'),
    getSummary: () => request<any[]>('/tables/summary'),
    printProvisionalDefault: (tableId: number, printerId?: number) =>
      request<any>(`/tables/${tableId}/provisional-invoice/print-default${printerId ? `?printer_id=${printerId}` : ''}`, { method: 'POST' }),
    openProvisionalInvoicePrint: async (tableId: number) => {
      const token = getToken();
      const base = getBaseUrl();
      const res = await fetch(`${base}/tables/${tableId}/provisional-invoice/print`, {
        headers: token ? { Authorization: `Bearer ${token}` } : {},
      });
      if (!res.ok) {
        let msg = 'خطا در دریافت پیش‌فاکتور میز';
        try {
          const j = await res.json();
          if (j?.detail) msg = String(j.detail);
        } catch {}
        throw new Error(msg);
      }
      const htmlText = await res.text();
      // Print in-place via a hidden iframe — NEVER open a new browser tab/popup
      const iframe = document.createElement('iframe');
      iframe.style.position = 'fixed';
      iframe.style.right = '0';
      iframe.style.bottom = '0';
      iframe.style.width = '0';
      iframe.style.height = '0';
      iframe.style.border = '0';
      iframe.style.visibility = 'hidden';
      document.body.appendChild(iframe);
      const doc = iframe.contentWindow?.document;
      if (doc && iframe.contentWindow) {
        doc.open();
        doc.write(htmlText);
        doc.close();
        const triggerPrint = () => {
          try {
            iframe.contentWindow?.focus();
            iframe.contentWindow?.print();
          } catch {}
          setTimeout(() => {
            try { iframe.remove(); } catch {}
          }, 1500);
        };
        // Wait for the embedded Vazirmatn @font-face to load so the printed
        // slip uses the exact same font as the invoice, never a fallback.
        const fontsReady = iframe.contentWindow?.document?.fonts?.ready;
        if (fontsReady && typeof fontsReady.then === 'function') {
          Promise.race([
            fontsReady,
            new Promise((resolve) => setTimeout(resolve, 1200)),
          ]).then(() => setTimeout(triggerPrint, 60));
        } else {
          setTimeout(triggerPrint, 300);
        }
      } else {
        iframe.remove();
      }
      return true;
    },
    create: (data: any) => request<any>('/tables', { method: 'POST', body: JSON.stringify(data) }),
    update: (id: number, data: any) => request<any>(`/tables/${id}`, { method: 'PUT', body: JSON.stringify(data) }),
    updateHourlyRate: (tableId: number, hourlyRate: number | null) =>
      request<any>(`/tables/${tableId}/hourly-rate`, {
        method: 'PUT',
        body: JSON.stringify({ custom_hourly_rate: hourlyRate }),
      }),
    delete: (id: number) => request<any>(`/tables/${id}`, { method: 'DELETE' }),
    changeGame: (tableId: number, data: { new_boardgame_id?: number; game_id?: number; boardgame_id?: number; mode?: string; add_simultaneous?: boolean; notes?: string }) =>
      request<any>(`/tables/${tableId}/change-game`, { method: 'POST', body: JSON.stringify(data) }),
    addGame: (tableId: number, data: { new_boardgame_id?: number; game_id?: number; boardgame_id?: number; notes?: string }) =>
      request<any>(`/tables/${tableId}/add-game`, { method: 'POST', body: JSON.stringify(data) }),
    stopSegment: (tableId: number, segmentId: number) =>
      request<any>(`/tables/${tableId}/segments/${segmentId}/stop`, { method: 'POST' }),
    stopGame: (tableId: number) =>
      request<any>(`/tables/${tableId}/stop-game`, { method: 'POST' }),
    resumeGame: (tableId: number, data?: { boardgame_id?: number; notes?: string }) =>
      request<any>(`/tables/${tableId}/resume-game`, { method: 'POST', body: data ? JSON.stringify(data) : undefined }),
    cancel: (tableId: number, notifyKitchen: boolean = false) =>
      request<any>(`/tables/${tableId}/cancel?notify_kitchen=${notifyKitchen}`, { method: 'POST' }),
    transfer: (tableId: number, targetTableId: number, notes?: string, notifyKitchen: boolean = false) =>
      request<any>(`/tables/${tableId}/transfer`, {
        method: 'POST',
        body: JSON.stringify({ target_table_id: targetTableId, notes, notify_kitchen: notifyKitchen }),
      }),
    getPlayers: (tableId: number) => request<any[]>(`/tables/${tableId}/players`),
    setNonBoardgameCustomer: (tableId: number, customerId: number | null) => request<any>(`/tables/${tableId}/non-boardgame-customer`, { method: 'PUT', body: JSON.stringify({ customer_id: customerId }) }),
    occupyNonBoardgame: (tableId: number) =>
      request<any>(`/tables/${tableId}/occupy-non-boardgame`, { method: 'POST' }),
    getCheckoutPreview: (tableId: number) =>
      request<any>(`/tables/${tableId}/checkout-preview`),
    checkout: (tableId: number, data: any) =>
      request<any>(`/tables/${tableId}/checkout`, {
        method: 'POST',
        body: JSON.stringify(data),
      }),
  },

  boardgames: {
    list: (params?: { category?: string; status?: string; search?: string; difficulty?: string; ownership_type?: string; is_original?: boolean; players?: number; shelf_id?: number; staff_id?: number; limit?: number; skip?: number }) => {
      const q = new URLSearchParams();
      if (params) {
        Object.entries(params).forEach(([k, v]) => {
          if (v !== undefined && v !== null && v !== '') q.append(k, String(v));
        });
      }
      const qs = q.toString();
      return request<any[]>(`/boardgames${qs ? `?${qs}` : ''}`);
    },
    getStaffProficiency: () => request<any[]>('/boardgames/staff-proficiency'),
    get: (id: number) => request<any>(`/boardgames/${id}`),
    create: (data: any) => request<any>('/boardgames', { method: 'POST', body: JSON.stringify(data) }),
    update: (id: number, data: any) => request<any>(`/boardgames/${id}`, { method: 'PUT', body: JSON.stringify(data) }),
    delete: (id: number) => request<any>(`/boardgames/${id}`, { method: 'DELETE' }),
    getByQr: (qrCode: string) => request<any>(`/boardgames/qr/${qrCode}`),
    getGoogleSheetsStatus: () => request<any>('/boardgames/google-sheets/status'),
    updateGoogleSheetsConfig: (data: any) =>
      request<any>('/boardgames/google-sheets/config', { method: 'PUT', body: JSON.stringify(data) }),
    pushToGoogleSheets: () => request<any>('/boardgames/google-sheets/push', { method: 'POST' }),
    pullFromGoogleSheets: () => request<any>('/boardgames/google-sheets/pull', { method: 'POST' }),
  },

  shelves: {
    list: () => request<any[]>('/shelves'),
    getAvailablePositions: () => request<any[]>('/shelves/positions/available'),
    create: (data: any) => request<any>('/shelves', { method: 'POST', body: JSON.stringify(data) }),
    createPosition: (shelfId: number, data: any) =>
      request<any>(`/shelves/${shelfId}/positions`, { method: 'POST', body: JSON.stringify(data) }),
    deletePosition: (positionId: number) => request<any>(`/shelves/positions/${positionId}`, { method: 'DELETE' }),
    delete: (shelfId: number, force: boolean = true) => request<any>(`/shelves/${shelfId}?force=${force}`, { method: 'DELETE' }),
    moveBoardgame: (data: {
      boardgame_id: number;
      target_shelf_id?: number | null;
      target_level?: number | null;
      target_position?: number | null;
      target_position_id?: number | null;
      unassign?: boolean;
    }) => request<any>('/shelves/move-boardgame', { method: 'POST', body: JSON.stringify(data) }),
  },

  sessions: {
    list: (params?: { status?: string; table_id?: number }) => {
      const q = new URLSearchParams(params as any).toString();
      return request<any[]>(`/sessions${q ? `?${q}` : ''}`);
    },
    getActive: () => request<any[]>('/sessions/active'),
    get: (id: number) => request<any>(`/sessions/${id}`),
    // Both start and create are supported for starting a session
    start: (data: { table_id: number; boardgame_id: number; number_of_players: number; customer_id?: number; customer_ids?: number[]; notes?: string }) =>
      request<any>('/sessions', { method: 'POST', body: JSON.stringify(data) }),
    create: (data: { table_id: number; boardgame_id: number; number_of_players: number; customer_id?: number; customer_ids?: number[]; notes?: string }) =>
      request<any>('/sessions', { method: 'POST', body: JSON.stringify(data) }),
    changeGame: (sessionId: number, data: { new_boardgame_id?: number; game_id?: number; boardgame_id?: number; mode?: string; add_simultaneous?: boolean; notes?: string }) =>
      request<any>(`/sessions/${sessionId}/change-game`, { method: 'POST', body: JSON.stringify(data) }),
    addGame: (sessionId: number, data: { new_boardgame_id?: number; game_id?: number; boardgame_id?: number; notes?: string }) =>
      request<any>(`/sessions/${sessionId}/add-game`, { method: 'POST', body: JSON.stringify(data) }),
    stopSegment: (sessionId: number, segmentId: number) =>
      request<any>(`/sessions/${sessionId}/segments/${segmentId}/stop`, { method: 'POST' }),
    getSegments: (sessionId: number) => request<any[]>(`/sessions/${sessionId}/segments`),
    getCheckoutPreview: (sessionId: number) => request<any>(`/sessions/${sessionId}/checkout-preview`),
    checkout: (sessionId: number, data: { payment_method: string; payment_allocations?: Array<{ payment_method: string; amount: number; reference_code?: string }>; staff_employee_id?: number; custom_discount_amount?: number; discount_target?: string; discount_type?: string; discount_value?: number; customer_id?: number; customer_ids?: number[]; notes?: string; selected_participant_ids?: number[]; selected_order_item_ids?: number[]; selected_order_item_quantities?: Record<number, number>; expected_item_versions?: Record<number, number>; selected_game_service_ids?: number[]; is_early_settlement?: boolean; tax_enabled?: boolean }) =>
      request<any>(`/sessions/${sessionId}/checkout`, { method: 'POST', body: JSON.stringify(data) }),
    cancel: (sessionId: number) => request<any>(`/sessions/${sessionId}/cancel`, { method: 'POST' }),
    delete: (sessionId: number) => request<any>(`/sessions/${sessionId}`, { method: 'DELETE' }),
    stopGame: (sessionId: number) => request<any>(`/sessions/${sessionId}/stop-game`, { method: 'POST' }),
    resumeGame: (sessionId: number, data?: { boardgame_id?: number; notes?: string }) => request<any>(`/sessions/${sessionId}/resume-game`, { method: 'POST', body: data ? JSON.stringify(data) : undefined }),
    pausePlayer: (sessionId: number, playerId: number) => request<any>(`/sessions/${sessionId}/players/${playerId}/pause`, { method: 'POST' }),
    resumePlayer: (sessionId: number, playerId: number) => request<any>(`/sessions/${sessionId}/players/${playerId}/resume`, { method: 'POST' }),
    setCustomer: (sessionId: number, customerId: number | null) =>
      request<any>(`/sessions/${sessionId}/customer?customer_id=${customerId !== null ? customerId : ""}`, { method: 'PUT' }),
    getPlayers: (sessionId: number) => request<any[]>(`/sessions/${sessionId}/players`),
    getParticipants: (sessionId: number) => request<any[]>(`/sessions/${sessionId}/players`),
    addPlayer: (sessionId: number, data: any) =>
      request<any>(`/sessions/${sessionId}/players`, { method: 'POST', body: JSON.stringify(data) }),
    addParticipant: (sessionId: number, data: any) =>
      request<any>(`/sessions/${sessionId}/players`, { method: 'POST', body: JSON.stringify(data) }),
    updatePlayer: (sessionId: number, playerId: number, data: any) =>
      request<any>(`/sessions/${sessionId}/players/${playerId}`, { method: 'PUT', body: JSON.stringify(data) }),
    updateParticipant: (sessionId: number, playerId: number, data: any) =>
      request<any>(`/sessions/${sessionId}/players/${playerId}`, { method: 'PUT', body: JSON.stringify(data) }),
    removePlayer: (sessionId: number, playerId: number) =>
      request<any>(`/sessions/${sessionId}/players/${playerId}`, { method: 'DELETE' }),
    removeParticipant: (sessionId: number, playerId: number) =>
      request<any>(`/sessions/${sessionId}/players/${playerId}`, { method: 'DELETE' }),
    settlePlayer: (sessionId: number, playerId: number, data?: any) =>
      request<any>(`/sessions/${sessionId}/players/${playerId}/settle`, { method: 'POST', body: JSON.stringify(data || {}) }),
    settleParticipant: (sessionId: number, playerId: number, data?: any) =>
      request<any>(`/sessions/${sessionId}/players/${playerId}/settle`, { method: 'POST', body: JSON.stringify(data || {}) }),
    registerPlayerToClub: (sessionId: number, playerId: number, data: { name?: string; phone?: string; customer_id?: number; notes?: string }) =>
      request<any>(`/sessions/${sessionId}/players/${playerId}/register-club`, { method: 'POST', body: JSON.stringify(data) }),
    upgradePlayerSubscription: (sessionId: number, playerId: number, data: { level_id?: number; level_name: string; phone?: string; name?: string; notes?: string }) =>
      request<any>(`/sessions/${sessionId}/players/${playerId}/upgrade-subscription`, { method: 'POST', body: JSON.stringify(data) }),
  },


  gameServices: {
    list: (params?: { is_active?: boolean }) => {
      const q = new URLSearchParams();
      if (params?.is_active !== undefined) q.append('is_active', String(params.is_active));
      const qs = q.toString();
      return request<any[]>(`/game-services${qs ? `?${qs}` : ''}`);
    },
    get: (id: number) => request<any>(`/game-services/${id}`),
    create: (data: any) => request<any>('/game-services', { method: 'POST', body: JSON.stringify(data) }),
    update: (id: number, data: any) => request<any>(`/game-services/${id}`, { method: 'PUT', body: JSON.stringify(data) }),
    delete: (id: number) => request<any>(`/game-services/${id}`, { method: 'DELETE' }),
    permanentDelete: (id: number) => request<any>(`/game-services/${id}/permanent`, { method: 'DELETE' }),
    listTableServices: (tableId: number) => request<any[]>(`/game-services/tables/${tableId}`),
    addServiceToTable: (tableId: number, data: { game_service_id: number; quantity?: number; participant_id?: number; notes?: string }) =>
      request<any>(`/game-services/tables/${tableId}`, { method: 'POST', body: JSON.stringify(data) }),
    removeServiceFromTable: (tableId: number, serviceId: number) =>
      request<any>(`/game-services/tables/${tableId}/${serviceId}`, { method: 'DELETE' }),
  },

  invoices: {
    list: (params?: any) => {
      const q = new URLSearchParams();
      if (params) {
        Object.entries(params).forEach(([k, v]) => {
          if (v !== undefined && v !== null && v !== '') q.append(k, String(v));
        });
      }
      return request<any[]>(`/invoices?${q.toString()}`);
    },
    get: (id: number) => request<any>(`/invoices/${id}`),
    createManual: (data: any) => request<any>('/invoices/manual', { method: 'POST', body: JSON.stringify(data) }),
    create: (data: any) => request<any>('/invoices/manual', { method: 'POST', body: JSON.stringify(data) }),
    update: (id: number, data: any) => request<any>(`/invoices/${id}`, { method: 'PUT', body: JSON.stringify(data) }),
    void: (id: number, data?: { reason?: string }) => request<any>(`/invoices/${id}/void`, { method: 'POST', body: JSON.stringify(data || {}) }),
    cancel: (id: number, data?: { reason?: string }) => request<any>(`/invoices/${id}/cancel`, { method: 'POST', body: JSON.stringify(data || {}) }),
    delete: (id: number) => request<any>(`/invoices/${id}`, { method: 'DELETE' }),
    permanentDelete: (id: number) => request<any>(`/invoices/${id}/permanent`, { method: 'DELETE' }),
    restore: (id: number) => request<any>(`/invoices/${id}/restore`, { method: 'POST' }),
    printDefault: (id: number) => request(`/invoices/${id}/print-default`, { method: 'POST' }),
    dispatchPos: (id: number) => request<any>(`/invoices/${id}/dispatch-pos`, { method: 'POST' }),
    exportExcel: async (params?: any, filename?: string) => {
      const q = new URLSearchParams();
      if (params) {
        Object.entries(params).forEach(([k, v]) => {
          if (v !== undefined && v !== null && String(v) !== "") q.append(k, String(v));
        });
      }
      const token = getToken();
      const headers: Record<string, string> = {};
      if (token) {
        headers["Authorization"] = `Bearer ${token}`;
      }
      const qs = q.toString();
      const url = `${getBaseUrl()}/invoices/export/excel${qs ? `?${qs}` : ""}`;
      const response = await fetch(url, { headers });
      if (!response.ok) {
        throw new Error("خطا در دریافت فایل اکسل فاکتورها");
      }
      const blob = await response.blob();
      const downloadUrl = window.URL.createObjectURL(blob);
      const a = document.createElement("a");
      a.href = downloadUrl;
      a.download = filename || `invoices_export_${new Date().toISOString().slice(0, 10)}.xlsx`;
      document.body.appendChild(a);
      a.click();
      a.remove();
      window.URL.revokeObjectURL(downloadUrl);
    },
  },

  reservations: {
    list: (params?: { status?: string; phone?: string; reservation_date?: string; table_id?: number }) => {
      const q = new URLSearchParams();
      if (params) {
        Object.entries(params).forEach(([k, v]) => {
          if (v !== undefined && v !== null && v !== '') q.append(k, String(v));
        });
      }
      const qs = q.toString();
      return request<any[]>(`/reservations${qs ? `?${qs}` : ''}`);
    },
    create: (data: any) => request<any>('/reservations', { method: 'POST', body: JSON.stringify(data) }),
    update: (id: number, data: any) => request<any>(`/reservations/${id}`, { method: 'PUT', body: JSON.stringify(data) }),
    delete: (id: number) => request<any>(`/reservations/${id}`, { method: 'DELETE' }),
  },

  customers: {
    list: (params?: string | { search?: string; level_id?: number | string; membership_level_id?: number | string; is_club_member?: boolean; limit?: number; skip?: number }) => {
      const q = new URLSearchParams();
      if (typeof params === 'string') {
        if (params) q.append('search', params);
      } else if (params && typeof params === 'object') {
        if (params.search) q.append('search', params.search);
        const lvl = params.membership_level_id ?? params.level_id;
        if (lvl) q.append('membership_level_id', String(lvl));
        if (params.is_club_member !== undefined) q.append('is_club_member', String(params.is_club_member));
        if (params.limit !== undefined) q.append('limit', String(params.limit));
        if (params.skip !== undefined) q.append('skip', String(params.skip));
      }
      const qs = q.toString();
      return request<any[]>(`/customers${qs ? `?${qs}` : ''}`);
    },
    get: (id: number) => request<any>(`/customers/${id}`),
    create: (data: any) => request<any>('/customers', { method: 'POST', body: JSON.stringify(data) }),
    update: (id: number, data: any) => request<any>(`/customers/${id}`, { method: 'PUT', body: JSON.stringify(data) }),
    delete: (id: number) => request<any>(`/customers/${id}`, { method: 'DELETE' }),
    adjustPoints: (id: number, pointsChange: number, reason: string) =>
      request<any>(`/customers/${id}/points`, { method: 'POST', body: JSON.stringify({ points_change: pointsChange, reason }) }),
    getMembershipLevels: (params?: { active_only?: boolean; tier_type?: string }) => {
      const q = new URLSearchParams();
      if (params?.active_only) q.append('active_only', 'true');
      if (params?.tier_type) q.append('tier_type', params.tier_type);
      const qs = q.toString();
      return request<any[]>(`/customers/membership-levels${qs ? `?${qs}` : ''}`);
    },
    createMembershipLevel: (data: any) =>
      request<any>('/customers/membership-levels', { method: 'POST', body: JSON.stringify(data) }),
    updateMembershipLevel: (levelId: number, data: any) =>
      request<any>(`/customers/membership-levels/${levelId}`, { method: 'PUT', body: JSON.stringify(data) }),
    deleteMembershipLevel: (levelId: number) =>
      request<any>(`/customers/membership-levels/${levelId}`, { method: 'DELETE' }),
    exportExcel: async (params?: { search?: string; membership_level_id?: number; is_club_member?: boolean }, filename?: string) => {
      const token = getToken();
      const headers: Record<string, string> = {};
      if (token) headers["Authorization"] = `Bearer ${token}`;
      const q = new URLSearchParams();
      if (params) {
        Object.entries(params).forEach(([k, v]) => {
          if (v !== undefined && v !== null && v !== '') q.append(k, String(v));
        });
      }
      const qs = q.toString();
      const url = `${getBaseUrl()}/customers/export/excel${qs ? `?${qs}` : ''}`;
      const response = await fetch(url, { headers });
      if (!response.ok) throw new Error("خطا در دریافت فایل اکسل باشگاه مشتریان");
      const blob = await response.blob();
      const downloadUrl = window.URL.createObjectURL(blob);
      const a = document.createElement("a");
      a.href = downloadUrl;
      a.download = filename || `club_customers_${new Date().toISOString().slice(0, 10)}.xlsx`;
      document.body.appendChild(a);
      a.click();
      a.remove();
      window.URL.revokeObjectURL(downloadUrl);
    },
    removePaidLevel: (id: number, reason?: string) => request<any>(`/customers/${id}/remove-paid-level`, { method: 'POST', body: JSON.stringify({ reason }) }),
    upgradeSubscription: (id: number, levelIdentifier: string | number, notes?: string) => {
      const body = typeof levelIdentifier === 'number'
        ? { level_id: levelIdentifier, notes }
        : { level_name: String(levelIdentifier), notes };
      return request<any>(`/customers/${id}/upgrade-subscription`, { method: 'POST', body: JSON.stringify(body) });
    },
  },

  products: {
    list: (categoryOrParams?: string | { category?: string; available_only?: boolean }) => {
      if (!categoryOrParams) return request<any[]>('/products');
      if (typeof categoryOrParams === 'string') {
        return request<any[]>(`/products?category=${encodeURIComponent(categoryOrParams)}`);
      }
      const q = new URLSearchParams();
      if (categoryOrParams.category) q.append('category', categoryOrParams.category);
      if (categoryOrParams.available_only) q.append('available_only', 'true');
      const qs = q.toString();
      return request<any[]>(`/products${qs ? `?${qs}` : ''}`);
    },
    exportHtmlMenu: async (categories?: string[]) => {
      const token = getToken();
      const base = getBaseUrl();
      const q = new URLSearchParams();
      if (categories && categories.length > 0) {
        categories.forEach((c) => q.append('categories', c));
      }
      const qs = q.toString();
      const res = await fetch(`${base}/products/export/html-menu${qs ? `?${qs}` : ''}`, {
        headers: token ? { Authorization: `Bearer ${token}` } : {},
      });
      if (!res.ok) {
        let msg = 'خطا در تولید فایل منوی HTML';
        try {
          const j = await res.json();
          if (j?.detail) msg = String(j.detail);
        } catch {}
        throw new Error(msg);
      }
      const blob = await res.blob();
      const url = window.URL.createObjectURL(blob);
      const link = document.createElement('a');
      link.href = url;
      link.download = 'cafe-menu.html';
      document.body.appendChild(link);
      link.click();
      link.remove();
      window.URL.revokeObjectURL(url);
      return true;
    },
    create: (data: any) => request<any>('/products', { method: 'POST', body: JSON.stringify(data) }),
    update: (id: number, data: any) => request<any>(`/products/${id}`, { method: 'PUT', body: JSON.stringify(data) }),
    delete: (id: number) => request<any>(`/products/${id}`, { method: 'DELETE' }),
  },

  orders: {
    list: (params?: { table_id?: number; session_id?: number; customer_id?: number; payment_status?: string }) => {
      const q = new URLSearchParams();
      if (params) {
        Object.entries(params).forEach(([k, v]) => {
          if (v !== undefined && v !== null && v !== '') {
            q.append(k, String(v));
          }
        });
      }
      const qs = q.toString();
      return request<any[]>(`/orders${qs ? `?${qs}` : ''}`);
    },
    create: (data: { table_id?: number | null; session_id?: number | null; items: Array<{ product_id: number; quantity: number; participant_id?: number; is_shared?: boolean; notes?: string }>; notes?: string }) =>
      request<any>('/orders', { method: 'POST', body: JSON.stringify(data) }),
    updateItem: (orderId: number, itemId: number, data: { quantity: number; participant_id?: number; is_shared?: boolean; notes?: string }) =>
      request<any>(`/orders/${orderId}/items/${itemId}`, { method: 'PUT', body: JSON.stringify(data) }),
    addItem: (orderId: number, data: { product_id: number; quantity: number; participant_id?: number; is_shared?: boolean; notes?: string }) =>
      request<any>(`/orders/${orderId}/items`, { method: 'POST', body: JSON.stringify(data) }),
    deleteItem: (orderId: number, itemId: number, notifyKitchen: boolean = false) =>
      request<any>(`/orders/${orderId}/items/${itemId}?notify_kitchen=${notifyKitchen}`, { method: 'DELETE' }),
    pay: (orderId: number) => request<any>(`/orders/${orderId}/pay`, { method: 'POST' }),
  },

  staffAccounts: {
    list: (includeInactive: boolean = true) =>
      request<any[]>(`/staff-accounts?include_inactive=${includeInactive}`),
    getTransactions: (employeeId: number) =>
      request<any[]>(`/staff-accounts/${employeeId}/transactions`),
    getReport: (employeeId: number, params?: { start_date?: string; end_date?: string }) => {
      const q = new URLSearchParams();
      if (params) {
        Object.entries(params).forEach(([k, v]) => {
          if (v !== undefined && v !== null && v !== '') q.append(k, String(v));
        });
      }
      const qs = q.toString();
      return request<any>(`/staff-accounts/${employeeId}/report${qs ? `?${qs}` : ''}`);
    },
    adjust: (employeeId: number, data: { new_balance?: number; difference?: number; reason: string }) =>
      request<any>(`/staff-accounts/${employeeId}/adjust`, { method: 'POST', body: JSON.stringify(data) }),
  },

  employees: {
    list: (isActive?: boolean | { is_active?: boolean }) => {
      const activeFlag = typeof isActive === 'object' && isActive !== null ? isActive.is_active : isActive;
      return request<any[]>(`/employees${activeFlag !== undefined ? `?is_active=${activeFlag}` : ''}`);
    },
    create: (data: any) => request<any>('/employees', { method: 'POST', body: JSON.stringify(data) }),
    update: (id: number, data: any) => request<any>(`/employees/${id}`, { method: 'PUT', body: JSON.stringify(data) }),
    delete: (employeeId: number) => request<any>(`/employees/${employeeId}`, { method: 'DELETE' }),
    listTrash: () => request<any[]>('/employees/trash'),
    restore: (employeeId: number) => request<any>(`/employees/${employeeId}/restore`, { method: 'POST' }),
    permanentDelete: (employeeId: number) => request<any>(`/employees/${employeeId}/permanent`, { method: 'DELETE' }),
    exportShiftsExcel: async (params?: { employee_id?: number; start_date?: string; end_date?: string }, filename?: string) => {
      const token = getToken();
      const headers: Record<string, string> = {};
      if (token) headers["Authorization"] = `Bearer ${token}`;
      const q = new URLSearchParams();
      if (params) {
        Object.entries(params).forEach(([k, v]) => {
          if (v !== undefined && v !== null && v !== '') q.append(k, String(v));
        });
      }
      const qs = q.toString();
      const url = `${getBaseUrl()}/employees/shifts/export/excel${qs ? `?${qs}` : ''}`;
      const response = await fetch(url, { headers });
      if (!response.ok) {
        let errMsg = "خطا در دریافت فایل اکسل شیفت‌های پرسنل";
        try {
          const errJson = await response.json();
          if (errJson?.detail) errMsg = errJson.detail;
        } catch {}
        throw new Error(errMsg);
      }
      const blob = await response.blob();
      const downloadUrl = window.URL.createObjectURL(blob);
      const a = document.createElement("a");
      a.href = downloadUrl;
      a.download = filename || `staff_shifts_${new Date().toISOString().slice(0, 10)}.xlsx`;
      document.body.appendChild(a);
      a.click();
      a.remove();
      window.URL.revokeObjectURL(downloadUrl);
    },
    getMyStatus: () => request<any>('/employees/my-status'),
    getAttendanceSummary: (period = 'daily') => request<any>(`/employees/attendance/summary?period=${period}`),
    clockIn: (employeeId: number, notes?: string) =>
      request<any>(`/employees/${employeeId}/clock-in`, { method: 'POST', body: JSON.stringify({ notes }) }),
    clockOut: (employeeId: number, notes?: string) =>
      request<any>(`/employees/${employeeId}/clock-out`, { method: 'POST', body: JSON.stringify({ notes }) }),
    listShifts: (params?: { employee_id?: number; start_date?: string; end_date?: string }) => {
      const q = new URLSearchParams();
      if (params) {
        Object.entries(params).forEach(([k, v]) => {
          if (v !== undefined && v !== null && v !== '') q.append(k, String(v));
        });
      }
      const qs = q.toString();
      return request<any[]>(`/employees/shifts/all${qs ? `?${qs}` : ''}`);
    },
    updateShift: (shiftId: number, data: { start_time?: string; end_time?: string; notes?: string }) =>
      request<any>(`/employees/shifts/${shiftId}`, { method: 'PUT', body: JSON.stringify(data) }),
    deleteShift: (shiftId: number) =>
      request<any>(`/employees/shifts/${shiftId}`, { method: 'DELETE' }),
    setAccount: (employeeId: number, data: any) =>
      request<any>(`/employees/${employeeId}/account`, { method: 'POST', body: JSON.stringify(data) }),
  },

  reports: {
    getDashboard: () => request<any>('/reports/dashboard'),
    getCustomers: () => request<any>('/reports/customers'),
    getBoardgames: (params?: any) => {
      const q = new URLSearchParams();
      if (params) {
        Object.entries(params).forEach(([k, v]) => {
          if (v !== undefined && v !== null && v !== '') q.append(k, String(v));
        });
      }
      const qs = q.toString();
      return request<any>(`/reports/boardgames${qs ? `?${qs}` : ''}`);
    },
    getTables: (params?: any) => {
      const q = new URLSearchParams();
      if (params) {
        Object.entries(params).forEach(([k, v]) => {
          if (v !== undefined && v !== null && v !== '') q.append(k, String(v));
        });
      }
      const qs = q.toString();
      return request<any>(`/reports/tables${qs ? `?${qs}` : ''}`);
    },
    getFinancial: (params?: any) => {
      const q = new URLSearchParams();
      if (params) {
        Object.entries(params).forEach(([k, v]) => {
          if (v !== undefined && v !== null && v !== '') q.append(k, String(v));
        });
      }
      const qs = q.toString();
      return request<any>(`/reports/financial${qs ? `?${qs}` : ''}`);
    },
    getPopularCafeItems: (params?: any) => {
      const q = new URLSearchParams();
      if (params) {
        Object.entries(params).forEach(([k, v]) => {
          if (v !== undefined && v !== null && v !== '') q.append(k, String(v));
        });
      }
      const qs = q.toString();
      return request<any>(`/reports/cafe-items${qs ? `?${qs}` : ''}`);
    },
    getCafeItems: (params?: any) => {
      const q = new URLSearchParams();
      if (params) {
        Object.entries(params).forEach(([k, v]) => {
          if (v !== undefined && v !== null && v !== '') q.append(k, String(v));
        });
      }
      const qs = q.toString();
      return request<any>(`/reports/cafe-items${qs ? `?${qs}` : ''}`);
    },
    exportBoardgamesExcel: async (paramsOrFilename?: any, maybeFilename?: string) => {
      const token = getToken();
      const headers: Record<string, string> = {};
      if (token) headers["Authorization"] = `Bearer ${token}`;
      const q = new URLSearchParams();
      if (typeof paramsOrFilename === 'object' && paramsOrFilename !== null) {
        Object.entries(paramsOrFilename).forEach(([k, v]) => {
          if (v !== undefined && v !== null && v !== '') q.append(k, String(v));
        });
      }
      const qs = q.toString();
      const url = `${getBaseUrl()}/reports/boardgames/export/excel${qs ? `?${qs}` : ''}`;
      const response = await fetch(url, { headers });
      if (!response.ok) throw new Error("خطا در دریافت فایل اکسل گزارش بردگیم‌ها");
      const blob = await response.blob();
      const downloadUrl = window.URL.createObjectURL(blob);
      const a = document.createElement("a");
      a.href = downloadUrl;
      const fn = typeof paramsOrFilename === 'string' ? paramsOrFilename : maybeFilename;
      a.download = fn || `boardgames_report_${new Date().toISOString().slice(0, 10)}.xlsx`;
      document.body.appendChild(a);
      a.click();
      a.remove();
      window.URL.revokeObjectURL(downloadUrl);
    },
    exportCafeItemsExcel: async (paramsOrFilename?: any, maybeFilename?: string) => {
      const token = getToken();
      const headers: Record<string, string> = {};
      if (token) headers["Authorization"] = `Bearer ${token}`;
      const q = new URLSearchParams();
      if (typeof paramsOrFilename === 'object' && paramsOrFilename !== null) {
        Object.entries(paramsOrFilename).forEach(([k, v]) => {
          if (v !== undefined && v !== null && v !== '') q.append(k, String(v));
        });
      }
      const qs = q.toString();
      const url = `${getBaseUrl()}/reports/cafe-items/export/excel${qs ? `?${qs}` : ''}`;
      const response = await fetch(url, { headers });
      if (!response.ok) throw new Error("خطا در دریافت فایل اکسل گزارش اقلام کافه");
      const blob = await response.blob();
      const downloadUrl = window.URL.createObjectURL(blob);
      const a = document.createElement("a");
      a.href = downloadUrl;
      const fn = typeof paramsOrFilename === 'string' ? paramsOrFilename : maybeFilename;
      a.download = fn || `popular_cafe_items_${new Date().toISOString().slice(0, 10)}.xlsx`;
      document.body.appendChild(a);
      a.click();
      a.remove();
      window.URL.revokeObjectURL(downloadUrl);
    },
    exportTablesExcel: async (paramsOrFilename?: any, maybeFilename?: string) => {
      const token = getToken();
      const headers: Record<string, string> = {};
      if (token) headers["Authorization"] = `Bearer ${token}`;
      const q = new URLSearchParams();
      if (typeof paramsOrFilename === 'object' && paramsOrFilename !== null) {
        Object.entries(paramsOrFilename).forEach(([k, v]) => {
          if (v !== undefined && v !== null && v !== '') q.append(k, String(v));
        });
      }
      const qs = q.toString();
      const url = `${getBaseUrl()}/reports/tables/export/excel${qs ? `?${qs}` : ''}`;
      const response = await fetch(url, { headers });
      if (!response.ok) throw new Error("خطا در دریافت فایل اکسل گزارش کارکرد میزها");
      const blob = await response.blob();
      const downloadUrl = window.URL.createObjectURL(blob);
      const a = document.createElement("a");
      a.href = downloadUrl;
      const fn = typeof paramsOrFilename === 'string' ? paramsOrFilename : maybeFilename;
      a.download = fn || `tables_report_${new Date().toISOString().slice(0, 10)}.xlsx`;
      document.body.appendChild(a);
      a.click();
      a.remove();
      window.URL.revokeObjectURL(downloadUrl);
    },
  },

  settings: {
    get: () => request<any>('/settings'),
    update: (data: any) => request<any>('/settings', { method: 'PUT', body: JSON.stringify(data) }),
    checkNormalCafeMode: () => request<{ normal_cafe_mode: boolean; can_enable: boolean; active_boardgame_sessions: any[] }>('/settings/normal-cafe-mode/check'),
    getPrintTemplates: () => request<any>('/settings/print-templates'),
    getPrintPreviewHtml: async (params: {
      doc_type: 'invoice' | 'receipt' | 'kitchen' | 'kitchen_edit';
      font_family?: string;
      font_size?: number;
      paper_width?: '80mm' | '58mm';
    }) => {
      const token = getToken();
      const base = getBaseUrl();
      const q = new URLSearchParams();
      q.append('doc_type', params.doc_type);
      if (params.font_family) q.append('font_family', params.font_family);
      if (params.font_size !== undefined) q.append('font_size', String(params.font_size));
      if (params.paper_width) q.append('paper_width', params.paper_width);
      const res = await fetch(`${base}/settings/print-templates/preview?${q.toString()}`, {
        headers: token ? { Authorization: `Bearer ${token}` } : {},
      });
      if (!res.ok) return '';
      return await res.text();
    },
    updatePrintTemplates: (data: {
      invoice_font_family?: string;
      invoice_font_size?: number;
      receipt_font_family?: string;
      receipt_font_size?: number;
    }) => request<any>('/settings/print-templates', { method: 'PUT', body: JSON.stringify(data) }),
  },

  audit: {
    list: (paramsOrSkip: any = 0, maybeLimit = 50) => {
      const q = new URLSearchParams();
      if (typeof paramsOrSkip === 'object' && paramsOrSkip !== null) {
        Object.entries(paramsOrSkip).forEach(([k, v]) => {
          if (v !== undefined && v !== null && v !== '') q.append(k, String(v));
        });
      } else {
        q.append('skip', String(paramsOrSkip || 0));
        q.append('limit', String(maybeLimit || 50));
      }
      const qs = q.toString();
      return request<any[]>(`/audit${qs ? `?${qs}` : ''}`);
    },
    exportCsv: async (params?: any, filename?: string) => {
      const q = new URLSearchParams();
      if (params) {
        Object.entries(params).forEach(([k, v]) => {
          if (v !== undefined && v !== null && v !== '') q.append(k, String(v));
        });
      }
      const token = getToken();
      const headers: Record<string, string> = {};
      if (token) headers['Authorization'] = `Bearer ${token}`;
      const url = `${getBaseUrl()}/audit/export${q.toString() ? `?${q.toString()}` : ''}`;
      const res = await fetch(url, { headers });
      if (!res.ok) throw new Error('خطا در دانلود لاگ‌ها');
      const blob = await res.blob();
      const downloadUrl = window.URL.createObjectURL(blob);
      const a = document.createElement('a');
      a.href = downloadUrl;
      a.download = filename || `audit_logs_${new Date().toISOString().slice(0, 10)}.csv`;
      document.body.appendChild(a);
      a.click();
      a.remove();
      window.URL.revokeObjectURL(downloadUrl);
    },
    clear: (days?: number) =>
      request<any>(`/audit/clear${days !== undefined ? `?days=${days}` : ''}`, { method: 'DELETE' }),
  },

  backup: {
    status: () => request<any>('/backup/status'),
    export: (filePath?: string) =>
      request<any>('/backup/export', {
        method: 'POST',
        body: JSON.stringify({ file_path: filePath || undefined }),
      }),
    downloadUrl: () => {
      const token = getToken();
      return `${getBaseUrl()}/backup/download${token ? `?token=${encodeURIComponent(token)}` : ''}`;
    },
    downloadBlob: async () => {
      const token = getToken();
      const headers: Record<string, string> = {};
      if (token) {
        headers['Authorization'] = `Bearer ${token}`;
      }
      const url = `${getBaseUrl()}/backup/download${token ? `?token=${encodeURIComponent(token)}` : ''}`;
      const res = await fetch(url, {
        method: 'GET',
        headers,
      });
      if (!res.ok) {
        let errDetail = 'خطا در دانلود فایل پشتیبان';
        try {
          const errJson = await res.json();
          if (errJson.detail) {
            errDetail = typeof errJson.detail === 'string' ? errJson.detail : JSON.stringify(errJson.detail);
          }
        } catch {}
        throw new Error(errDetail);
      }
      return await res.blob();
    },
    import: (data: { file_path?: string; backup_data?: any; wipe_existing?: boolean }) =>
      request<any>('/backup/import', {
        method: 'POST',
        body: JSON.stringify(data),
      }),
    validate: (data: { file_path?: string; backup_data?: any; wipe_existing?: boolean }) =>
      request<any>('/backup/validate', {
        method: 'POST',
        body: JSON.stringify(data),
      }),
    upload: async (file: File, wipeExisting = true) => {
      const token = getToken();
      const formData = new FormData();
      formData.append('file', file);
      const res = await fetch(`${getBaseUrl()}/backup/upload?wipe_existing=${wipeExisting}`, {
        method: 'POST',
        headers: token ? { Authorization: `Bearer ${token}` } : {},
        body: formData,
      });

      if (res.status === 401) {
        if (typeof window !== 'undefined' && !window.location.pathname.includes('/login')) {
          clearAuth();
          window.location.href = '/login';
        }
        throw new Error('نشست کاربری شما منقضی شده است. لطفاً مجدداً وارد سامانه شوید.');
      }

      if (!res.ok) {
        let err = 'خطا در بارگذاری فایل پشتیبان';
        try {
          const text = await res.text();
          try {
            const j = JSON.parse(text);
            if (j.detail) {
              if (typeof j.detail === 'string') {
                err = j.detail;
              } else if (Array.isArray(j.detail)) {
                err = j.detail.map((e: any) => e.msg || e.message || JSON.stringify(e)).join('، ');
              } else {
                err = JSON.stringify(j.detail);
              }
            } else if (j.message) {
              err = j.message;
            }
          } catch {
            if (text && text.length < 250) {
              err = text;
            }
          }
        } catch {}
        throw new Error(err);
      }
      return res.json();
    },
  },
  inventory: {
    getItems: (params?: { search?: string; category?: string; stock_status?: string; is_active?: boolean; skip?: number; limit?: number }) => {
      const q = new URLSearchParams();
      if (params) {
        Object.entries(params).forEach(([k, v]) => {
          if (v !== undefined && v !== null && String(v) !== "") q.append(k, String(v));
        });
      }
      const qs = q.toString();
      return request<any[]>(`/inventory/items${qs ? `?${qs}` : ""}`);
    },
    getItem: (id: number) => request<any>(`/inventory/items/${id}`),
    createItem: (data: any) => request<any>("/inventory/items", { method: "POST", body: JSON.stringify(data) }),
    updateItem: (id: number, data: any) => request<any>(`/inventory/items/${id}`, { method: "PUT", body: JSON.stringify(data) }),
    deactivateItem: (id: number) => request<any>(`/inventory/items/${id}/deactivate`, { method: "POST" }),
    permanentDeleteItem: (id: number) => request<any>(`/inventory/items/${id}/permanent`, { method: "DELETE" }),
    deleteItem: (id: number, permanent = false) => request<any>(`/inventory/items/${id}${permanent ? '?permanent=true' : ''}`, { method: "DELETE" }),
    getItemTransactions: (id: number, params?: { skip?: number; limit?: number }) => {
      const q = new URLSearchParams();
      if (params) {
        Object.entries(params).forEach(([k, v]) => {
          if (v !== undefined && v !== null && String(v) !== "") q.append(k, String(v));
        });
      }
      const qs = q.toString();
      return request<any[]>(`/inventory/items/${id}/transactions${qs ? `?${qs}` : ""}`);
    },
    getCategories: () => request<string[]>("/inventory/categories"),
    getReceipts: (params?: { supplier?: string; start_date?: string; end_date?: string; skip?: number; limit?: number }) => {
      const q = new URLSearchParams();
      if (params) {
        Object.entries(params).forEach(([k, v]) => {
          if (v !== undefined && v !== null && String(v) !== "") q.append(k, String(v));
        });
      }
      const qs = q.toString();
      return request<any[]>(`/inventory/receipts${qs ? `?${qs}` : ""}`);
    },
    getReceipt: (id: number) => request<any>(`/inventory/receipts/${id}`),
    createReceipt: (data: any) => request<any>("/inventory/receipts", { method: "POST", body: JSON.stringify(data) }),
    deleteReceipt: (id: number) => request<any>(`/inventory/receipts/${id}`, { method: "DELETE" }),
    createAdjustment: (data: any) => request<any>("/inventory/adjustments", { method: "POST", body: JSON.stringify(data) }),
    getRecipes: (isActive?: boolean) =>
      request<any[]>(`/inventory/recipes${isActive !== undefined ? `?is_active=${isActive}` : ""}`),
    getRecipe: (productId: number) => request<any>(`/inventory/recipes/${productId}`),
    saveRecipe: (productId: number, data: any) =>
      request<any>(`/inventory/recipes/${productId}`, { method: "POST", body: JSON.stringify(data) }),
    deleteRecipe: (productId: number) =>
      request<any>(`/inventory/recipes/${productId}`, { method: "DELETE" }),
    getShoppingList: (includePurchased = false) =>
      request<any[]>(`/inventory/shopping-list?include_purchased=${includePurchased}`),
    addShoppingListEntry: (data: any) =>
      request<any>("/inventory/shopping-list", { method: "POST", body: JSON.stringify(data) }),
    updateShoppingListEntry: (id: number, data: any) =>
      request<any>(`/inventory/shopping-list/${id}`, { method: "PUT", body: JSON.stringify(data) }),
    deleteShoppingListEntry: (id: number) =>
      request<any>(`/inventory/shopping-list/${id}`, { method: "DELETE" }),
    toggleShoppingListPurchased: (id: number) =>
      request<any>(`/inventory/shopping-list/${id}/mark-purchased`, { method: "POST" }),
    autoGenerateShoppingList: () =>
      request<any>("/inventory/shopping-list/auto-generate", { method: "POST" }),
    getDashboardStats: () => request<any>("/inventory/reports/dashboard"),
    getBatches: (params?: { item_id?: number; only_available?: boolean; skip?: number; limit?: number }) => {
      const q = new URLSearchParams();
      if (params) {
        Object.entries(params).forEach(([k, v]) => {
          if (v !== undefined && v !== null && String(v) !== "") q.append(k, String(v));
        });
      }
      const qs = q.toString();
      return request<any[]>(`/inventory/batches${qs ? `?${qs}` : ""}`);
    },
    getItemBatches: (itemId: number) => request<any[]>(`/inventory/items/${itemId}/batches`),
    getDiscrepancies: (params?: { status?: string; invoice_id?: number; item_id?: number; skip?: number; limit?: number }) => {
      const q = new URLSearchParams();
      if (params) {
        Object.entries(params).forEach(([k, v]) => {
          if (v !== undefined && v !== null && String(v) !== "") q.append(k, String(v));
        });
      }
      const qs = q.toString();
      return request<any[]>(`/inventory/discrepancies${qs ? `?${qs}` : ""}`);
    },
    getDiscrepancy: (id: number) => request<any>(`/inventory/discrepancies/${id}`),
    resolveDiscrepancy: (id: number, data: { status: "REVIEWED" | "RESOLVED"; resolution_notes?: string }) =>
      request<any>(`/inventory/discrepancies/${id}/resolve`, { method: "PUT", body: JSON.stringify(data) }),
    getAllocations: (params?: { invoice_id?: number; batch_id?: number; item_id?: number; skip?: number; limit?: number }) => {
      const q = new URLSearchParams();
      if (params) {
        Object.entries(params).forEach(([k, v]) => {
          if (v !== undefined && v !== null && String(v) !== "") q.append(k, String(v));
        });
      }
      const qs = q.toString();
      return request<any[]>(`/inventory/allocations${qs ? `?${qs}` : ""}`);
    },
    getItemMovementReport: (itemId: number, dateFrom: string, dateTo: string) =>
      request<any>(`/inventory/reports/movement?item_id=${itemId}&date_from=${encodeURIComponent(dateFrom)}&date_to=${encodeURIComponent(dateTo)}`),
    exportMovementReportCsv: async (itemId: number, dateFrom: string, dateTo: string) => {
      const token = getToken();
      const headers: Record<string, string> = {};
      if (token) headers["Authorization"] = `Bearer ${token}`;
      const url = `${getBaseUrl()}/inventory/reports/movement/export/csv?item_id=${itemId}&date_from=${encodeURIComponent(dateFrom)}&date_to=${encodeURIComponent(dateTo)}`;
      const res = await fetch(url, { headers });
      if (!res.ok) throw new Error("خطا در دریافت خروجی CSV");
      const blob = await res.blob();
      const downloadUrl = window.URL.createObjectURL(blob);
      const a = document.createElement("a");
      a.href = downloadUrl;
      a.download = `inventory_movement_${itemId}_${new Date().toISOString().slice(0, 10)}.csv`;
      document.body.appendChild(a);
      a.click();
      document.body.removeChild(a);
    },
    deleteTransaction: (id: number, reason?: string) =>
      request<any>(`/inventory/transactions/${id}${reason ? `?reason=${encodeURIComponent(reason)}` : ""}`, {
        method: "DELETE",
      }),
    getTransaction: (id: number) => request<any>(`/inventory/transactions/${id}`),
    getTransactions: (params?: { item_id?: number; transaction_type?: string; invoice_id?: number; receipt_id?: number; start_date?: string; end_date?: string; skip?: number; limit?: number }) => {
      const q = new URLSearchParams();
      if (params) {
        Object.entries(params).forEach(([k, v]) => {
          if (v !== undefined && v !== null && String(v) !== "") q.append(k, String(v));
        });
      }
      const qs = q.toString();
      return request<any[]>(`/inventory/transactions${qs ? `?${qs}` : ""}`);
    },
  },

  tableGroups: {
    list: () => request<any[]>('/table-groups'),
    create: (data: { name: string; display_order?: number }) =>
      request<any>('/table-groups', { method: 'POST', body: JSON.stringify(data) }),
    update: (id: number, data: { name?: string; display_order?: number }) =>
      request<any>(`/table-groups/${id}`, { method: 'PUT', body: JSON.stringify(data) }),
    delete: (id: number, reassignToId?: number) => {
      const q = reassignToId ? `?reassign_to_id=${reassignToId}` : '';
      return request<any>(`/table-groups/${id}${q}`, { method: 'DELETE' });
    },
    reorder: (items: Array<{ id: number; display_order: number }>) =>
      request<any[]>('/table-groups/reorder', { method: 'PUT', body: JSON.stringify({ items }) }),
  },

  paymentMethods: {
    list: (params?: { active_only?: boolean }) => {
      const q = params?.active_only ? '?active_only=true' : '';
      return request<any[]>(`/payment-methods${q}`);
    },
    create: (data: { name: string; code: string; description?: string; pos_port?: string | null; display_order?: number; is_active?: boolean }) =>
      request<any>('/payment-methods', { method: 'POST', body: JSON.stringify(data) }),
    update: (id: number, data: any) =>
      request<any>(`/payment-methods/${id}`, { method: 'PUT', body: JSON.stringify(data) }),
    delete: (id: number) =>
      request<any>(`/payment-methods/${id}`, { method: 'DELETE' }),
    reorder: (items: Array<{ id: number; display_order: number }>) =>
      request<any[]>('/payment-methods/reorder', { method: 'PUT', body: JSON.stringify({ items }) }),
  },

  printers: {
    list: (params?: { active_only?: boolean }) => {
      const q = params?.active_only ? '?active_only=true' : '';
      return request<any[]>(`/printers${q}`);
    },
    get: (id: number) => request<any>(`/printers/${id}`),
    create: (data: any) =>
      request<any>('/printers', { method: 'POST', body: JSON.stringify(data) }),
    update: (id: number, data: any) =>
      request<any>(`/printers/${id}`, { method: 'PUT', body: JSON.stringify(data) }),
    delete: (id: number) =>
      request<any>(`/printers/${id}`, { method: 'DELETE' }),
    test: (id: number) =>
      request<any>(`/printers/${id}/test`, { method: 'POST' }),
    discoverUsb: () => request<{ devices: any[]; pyusb_available: boolean; message: string }>('/printers/usb/discover'),
    discoverOs: () => request<{ printers: any[]; default_printer?: string | null; platform?: string; error?: string | null; message: string }>('/printers/os/discover'),
  },

  kitchenTickets: {
    diff: (data: { invoice_id?: number; order_id?: number; table_id?: number; current_items: any[] }) =>
      request<{ has_changes: boolean; diffs: any[]; previous_state: any; current_state: any; ticket_text: string; table_name: string }>('/kitchen-tickets/diff', { method: 'POST', body: JSON.stringify(data) }),
    dispatch: (data: { invoice_id?: number; order_id?: number; table_id?: number; current_items: any[]; printer_ids?: number[] }) =>
      request<any>('/kitchen-tickets/dispatch', { method: 'POST', body: JSON.stringify(data) }),
    list: (params?: { invoice_id?: number; order_id?: number }) => {
      const q = new URLSearchParams();
      if (params?.invoice_id) q.append('invoice_id', String(params.invoice_id));
      if (params?.order_id) q.append('order_id', String(params.order_id));
      const qs = q.toString();
      return request<any[]>(`/kitchen-tickets${qs ? `?${qs}` : ''}`);
    },
    retry: (ticketId: number) =>
      request<any>(`/kitchen-tickets/${ticketId}/retry`, { method: 'POST' }),
    resend: (ticketId: number) =>
      request<any>(`/kitchen-tickets/${ticketId}/resend`, { method: 'POST' }),
    history: (params?: { date_from?: string; date_to?: string; ticket_type?: string; status?: string; search?: string; limit?: number }) => {
      const q = new URLSearchParams();
      if (params) {
        Object.entries(params).forEach(([k, v]) => {
          if (v !== undefined && v !== null && v !== '') q.append(k, String(v));
        });
      }
      const qs = q.toString();
      return request<any[]>(`/kitchen-tickets/history${qs ? `?${qs}` : ''}`);
    },
    getSnapshotHtml: async (ticketId: number) => {
      const token = getToken();
      const base = getBaseUrl();
      const res = await fetch(`${base}/kitchen-tickets/${ticketId}/html`, {
        headers: token ? { Authorization: `Bearer ${token}` } : {},
      });
      if (!res.ok) throw new Error('خطا در دریافت پیش‌نمایش فیش آشپزخانه');
      return await res.text();
    },
  },

  license: {
    getStatus: () => request<any>('/license/status'),
    activate: (license_key: string) =>
      request<{ message: string; license: any }>('/license/activate', {
        method: 'POST',
        body: JSON.stringify({ license_key }),
      }),
    getAudit: (limit: number = 25) => request<any[]>(`/license/audit?limit=${limit}`),
  },
};
