// One DataClient per page, shared by the islands on it.
import { DataClient } from '../lib/data/client.ts';

const clients = new Map<string, DataClient>();

export function getClient(base: string): DataClient {
  let c = clients.get(base);
  if (!c) {
    c = new DataClient(base);
    clients.set(base, c);
  }
  return c;
}
