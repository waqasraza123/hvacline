import { NextRequest } from "next/server";
import { handleTrial } from "@/features/google-trial/proxy";

export const runtime = "nodejs";

async function handle(
  request: NextRequest,
  context: { params: Promise<{ path: string[] }> },
) {
  return handleTrial(request, (await context.params).path.join("/"));
}

export const GET = handle;
export const POST = handle;
