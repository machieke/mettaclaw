import { describe, expect, it } from 'vitest';
import { compileMeTTaSchema, compileMeTTaSchemas } from '../src/schema/mettaCompiler';

describe('compileMeTTaSchema', () => {
  it('compiles a schema with field metadata', () => {
    const source = `
      (schema
        (version "1.0.0")
        (title "Test")
        (description "Demo")
        (field "token" string required secret label "Token" description "API token")
        (field "temperature" number optional min 0 max 2 default 0.7)
        (field "mode" string optional enum ("safe" "fast") default "safe")
      )
    `;

    const compiled = compileMeTTaSchema(source);
    expect(compiled.version).toBe('1.0.0');
    expect(compiled.title).toBe('Test');
    expect(compiled.fields).toHaveLength(3);

    const tokenField = compiled.fields.find((field) => field.name === 'token');
    expect(tokenField?.required).toBe(true);
    expect(tokenField?.secret).toBe(true);

    const modeField = compiled.fields.find((field) => field.name === 'mode');
    expect(modeField?.enum).toEqual(['safe', 'fast']);
  });

  it('rejects map key/version mismatch when compiling multiple schemas', () => {
    expect(() =>
      compileMeTTaSchemas({
        '1.0.0': `
          (schema
            (version "1.0.1")
            (field "foo" string optional)
          )
        `,
      }),
    ).toThrow(/mismatch/);
  });
});
