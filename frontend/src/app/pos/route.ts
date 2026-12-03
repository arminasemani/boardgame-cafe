import { NextRequest } from 'next/server';
import { proxyPosRequest } from './_proxy';

export const dynamic = 'force-dynamic';

export async function GET(req: NextRequest) {
  return proxyPosRequest(req, '');
}

export async function POST(req: NextRequest) {
  return proxyPosRequest(req, '');
}

export async function OPTIONS(req: NextRequest) {
  return proxyPosRequest(req, '');
}
