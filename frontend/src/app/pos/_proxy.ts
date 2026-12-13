import { NextRequest, NextResponse } from 'next/server';

function getBackendBaseUrl(): string {
  return (
    process.env.BACKEND_INTERNAL_URL ||
    (process.env.NODE_ENV === 'production' ? 'http://127.0.0.1:8000' : 'http://127.0.0.1:8000')
  ).replace(/\/+$/, '');
}

export async function proxyPosRequest(req: NextRequest, subPath: string): Promise<NextResponse> {
  const base = getBackendBaseUrl();
  const cleanSub = subPath ? `/${subPath.replace(/^\/+/, '')}` : '';
  const targetUrl = `${base}/pos${cleanSub}${req.nextUrl.search || ''}`;

  const fwdHeaders = new Headers();
  const forwardKeys = [
    'accept',
    'accept-language',
    'authorization',
    'content-type',
    'cookie',
    'x-csrf-token',
    'x-idempotency-key',
    'x-forwarded-for',
    'user-agent',
  ];
  for (const key of forwardKeys) {
    const val = req.headers.get(key);
    if (val !== null) {
      fwdHeaders.set(key, val);
    }
  }

  const method = req.method.toUpperCase();
  const hasBody = method !== 'GET' && method !== 'HEAD';
  const bodyBuf = hasBody ? await req.arrayBuffer() : undefined;

  try {
    const upstream = await fetch(targetUrl, {
      method,
      headers: fwdHeaders,
      body: hasBody && bodyBuf && bodyBuf.byteLength > 0 ? bodyBuf : undefined,
      redirect: 'manual',
      cache: 'no-store',
    });

    const respHeaders = new Headers();
    const contentType = upstream.headers.get('content-type');
    if (contentType) respHeaders.set('content-type', contentType);
    const cacheControl = upstream.headers.get('cache-control');
    if (cacheControl) respHeaders.set('cache-control', cacheControl);
    const pragma = upstream.headers.get('pragma');
    if (pragma) respHeaders.set('pragma', pragma);
    const location = upstream.headers.get('location');
    if (location) respHeaders.set('location', location);

    // Preserve multiple Set-Cookie headers (pos_token + pos_csrf)
    const anyHeaders = upstream.headers as unknown as { getSetCookie?: () => string[] };
    if (typeof anyHeaders.getSetCookie === 'function') {
      const cookies = anyHeaders.getSetCookie();
      for (const c of cookies) {
        respHeaders.append('set-cookie', c);
      }
    } else {
      const sc = upstream.headers.get('set-cookie');
      if (sc) respHeaders.append('set-cookie', sc);
    }

    const respBody = await upstream.arrayBuffer();
    return new NextResponse(respBody, {
      status: upstream.status,
      headers: respHeaders,
    });
  } catch (err) {
    return NextResponse.json(
      { detail: 'عدم دسترسی به سرور بک‌اند POS (پورت 8000)' },
      { status: 502 }
    );
  }
}
