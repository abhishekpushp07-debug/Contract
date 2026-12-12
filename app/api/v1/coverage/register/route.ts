import { register } from '../../../../../lib/register.ts';
import {
  MissingRevision, parseRegisterQuery, RegisterQueryError, selectRegister
} from '../../../../../lib/register-query.ts';
import { problem, reply } from '../../../../../lib/response.ts';

export function GET(request: Request) {
  try {
    const query = parseRegisterQuery(register, new URL(request.url).searchParams);
    return reply(request, selectRegister(register, query));
  } catch (error) {
    if (error instanceof RegisterQueryError) return problem(error instanceof MissingRevision ? 404 : 400, error.message);
    throw error;
  }
}
