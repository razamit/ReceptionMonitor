// Deletion form state: the two fields, their checks and the result of the call.
import { useMemo, useState } from 'react';
import { checkInput, cleanInput, DeleteRideManager, type DeleteInputError, type DeleteResult } from '../../lib/delete/DeleteRideManager.ts';

export type DeleteState = { phase: 'idle' } | { phase: 'sending' } | { phase: 'done'; result: DeleteResult };

export function useDeleteViewModel(ingestBase: string) {
  const manager = useMemo(() => new DeleteRideManager(ingestBase), [ingestBase]);
  const [rideId, setRideId] = useState('');
  const [code, setCode] = useState('');
  const [errors, setErrors] = useState<DeleteInputError[]>([]);
  const [state, setState] = useState<DeleteState>({ phase: 'idle' });

  async function submit() {
    if (state.phase === 'sending') return;
    const id = cleanInput(rideId).toLowerCase();
    const secret = cleanInput(code);
    const found = checkInput(id, secret);
    setErrors(found);
    if (found.length) {
      setState({ phase: 'idle' });
      return;
    }
    setState({ phase: 'sending' });
    const result = await manager.delete(id, secret);
    // Clear the code once the ride is gone, so it does not stay on screen.
    if (result.kind === 'deleted') setCode('');
    setState({ phase: 'done', result });
  }

  return { rideId, code, setRideId, setCode, errors, state, submit } as const;
}

export type DeleteViewModel = ReturnType<typeof useDeleteViewModel>;
