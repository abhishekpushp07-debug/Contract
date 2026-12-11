import { coverage } from '@/lib/search';
import { reply } from '@/lib/response';

export function GET(request: Request) {
  return reply(request, coverage);
}
