import { NextRequest } from 'next/server';
import { proxyPosRequest } from '../_proxy';

export const dynamic = 'force-dynamic';

type RouteCtx = { params: { path: string[] } };

export async function GET(req: NextRequest, ctx: RouteCtx) {
  return proxyPosRequest(req, (ctx.params.path || []).join('/'));
}

export async function POST(req: NextRequest, ctx: RouteCtx) {
  return proxyPosRequest(req, (ctx.params.path || []).join('/'));
}

export async function PUT(req: NextRequest, ctx: RouteCtx) {
  return proxyPosRequest(req, (ctx.params.path || []).join('/'));
}

export async function DELETE(req: NextRequest, ctx: RouteCtx) {
  return proxyPosRequest(req, (ctx.params.path || []).join('/'));
}

export async function PATCH(req: NextRequest, ctx: RouteCtx) {
  return proxyPosRequest(req, (ctx.params.path || []).join('/'));
}

export async function OPTIONS(req: NextRequest, ctx: RouteCtx) {
  return proxyPosRequest(req, (ctx.params.path || []).join('/'));
}
