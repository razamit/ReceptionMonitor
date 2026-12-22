// The attestation verifier (plan section 5, W28). Until W28 ships, every ride is
// unattested: the verdict is always false, so no header token can lift a ride to
// trust 2. W28 replaces verify() with Play Integrity and App Attest checks of the token
// over the ride's content hash.

export interface AttestationVerifier {
  /** Verdict for one request body. Only chunk 0 carries a token (ride.attestation). */
  verify(route: string, body: Record<string, unknown> | null): Promise<boolean>;
}

export class NoAttestation implements AttestationVerifier {
  verify(): Promise<boolean> {
    return Promise.resolve(false);
  }
}
