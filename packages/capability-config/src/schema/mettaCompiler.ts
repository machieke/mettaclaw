import { PrimitiveSchemaType, RuntimeSchema, RuntimeSchemaField } from '../types';

export type SExpr = string | number | boolean | SExpr[];

function tokenize(source: string): string[] {
  const tokens: string[] = [];
  const text = String(source ?? '');
  let i = 0;

  while (i < text.length) {
    const ch = text[i];

    if (/\s/.test(ch)) {
      i += 1;
      continue;
    }

    if (ch === ';') {
      while (i < text.length && text[i] !== '\n') {
        i += 1;
      }
      continue;
    }

    if (ch === '(' || ch === ')') {
      tokens.push(ch);
      i += 1;
      continue;
    }

    if (ch === '"') {
      let out = '';
      i += 1;
      while (i < text.length) {
        const c = text[i];
        if (c === '\\') {
          i += 1;
          if (i < text.length) {
            out += text[i];
            i += 1;
          }
          continue;
        }
        if (c === '"') {
          i += 1;
          break;
        }
        out += c;
        i += 1;
      }
      tokens.push(JSON.stringify(out));
      continue;
    }

    let atom = '';
    while (i < text.length && !/\s/.test(text[i]) && text[i] !== '(' && text[i] !== ')') {
      atom += text[i];
      i += 1;
    }
    if (atom) {
      tokens.push(atom);
    }
  }

  return tokens;
}

function parseAtom(token: string): SExpr {
  if (token.startsWith('"') && token.endsWith('"')) {
    return JSON.parse(token);
  }
  if (token === 'true') return true;
  if (token === 'false') return false;
  if (/^-?\d+(\.\d+)?$/.test(token)) {
    return Number(token);
  }
  return token;
}

function parseTokens(tokens: string[]): SExpr[] {
  let idx = 0;

  function parseExpr(): SExpr {
    const token = tokens[idx];
    if (token === undefined) {
      throw new Error('Unexpected EOF while parsing MeTTa schema');
    }

    if (token === '(') {
      idx += 1;
      const items: SExpr[] = [];
      while (idx < tokens.length && tokens[idx] !== ')') {
        items.push(parseExpr());
      }
      if (tokens[idx] !== ')') {
        throw new Error('Unclosed list in MeTTa schema');
      }
      idx += 1;
      return items;
    }

    if (token === ')') {
      throw new Error('Unexpected ) in MeTTa schema');
    }

    idx += 1;
    return parseAtom(token);
  }

  const forms: SExpr[] = [];
  while (idx < tokens.length) {
    forms.push(parseExpr());
  }
  return forms;
}

function asString(value: SExpr | undefined): string {
  if (typeof value === 'string') return value;
  if (typeof value === 'number' || typeof value === 'boolean') return String(value);
  throw new Error(`Expected string-like value, got: ${JSON.stringify(value)}`);
}

function asFieldType(value: SExpr | undefined): PrimitiveSchemaType {
  const text = asString(value).toLowerCase();
  if (text === 'string' || text === 'number' || text === 'boolean') {
    return text;
  }
  throw new Error(`Unsupported field type: ${text}`);
}

function compileField(expr: SExpr[]): RuntimeSchemaField {
  if (expr.length < 3) {
    throw new Error(`Field form requires at least name/type: ${JSON.stringify(expr)}`);
  }
  const name = asString(expr[1]);
  const type = asFieldType(expr[2]);

  const field: RuntimeSchemaField = {
    name,
    type,
    required: false,
  };

  let i = 3;
  while (i < expr.length) {
    const key = asString(expr[i]).toLowerCase();
    if (key === 'required') {
      field.required = true;
      i += 1;
      continue;
    }
    if (key === 'optional') {
      field.required = false;
      i += 1;
      continue;
    }
    if (key === 'secret') {
      field.secret = true;
      i += 1;
      continue;
    }

    const next = expr[i + 1];
    if (next === undefined) {
      throw new Error(`Missing value for field option '${key}' in ${name}`);
    }

    switch (key) {
      case 'label':
        field.label = asString(next);
        break;
      case 'description':
        field.description = asString(next);
        break;
      case 'default':
        field.defaultValue = next as unknown;
        break;
      case 'min':
        field.min = Number(asString(next));
        break;
      case 'max':
        field.max = Number(asString(next));
        break;
      case 'enum': {
        if (Array.isArray(next)) {
          field.enum = next.map((v) => {
            if (typeof v === 'string' || typeof v === 'number' || typeof v === 'boolean') {
              return v;
            }
            throw new Error(`Unsupported enum value for field '${name}'`);
          });
        } else if (typeof next === 'string' || typeof next === 'number' || typeof next === 'boolean') {
          field.enum = [next];
        } else {
          throw new Error(`Invalid enum value for field '${name}'`);
        }
        break;
      }
      default:
        throw new Error(`Unknown field option '${key}' on field '${name}'`);
    }

    i += 2;
  }

  return field;
}

export function compileMeTTaSchema(source: string): RuntimeSchema {
  const forms = parseTokens(tokenize(source));
  const schemaForm = forms.find(
    (f): f is SExpr[] => Array.isArray(f) && String(f[0] ?? '').toLowerCase() === 'schema',
  );

  if (!schemaForm) {
    throw new Error('Missing (schema ...) root form');
  }

  const schema: RuntimeSchema = {
    version: '',
    fields: [],
  };

  for (let i = 1; i < schemaForm.length; i += 1) {
    const item = schemaForm[i];
    if (!Array.isArray(item) || item.length === 0) {
      continue;
    }
    const head = asString(item[0]).toLowerCase();
    if (head === 'version') {
      schema.version = asString(item[1]);
      continue;
    }
    if (head === 'title') {
      schema.title = asString(item[1]);
      continue;
    }
    if (head === 'description') {
      schema.description = asString(item[1]);
      continue;
    }
    if (head === 'field') {
      schema.fields.push(compileField(item));
      continue;
    }
    throw new Error(`Unsupported schema form: ${head}`);
  }

  if (!schema.version) {
    throw new Error('Schema form must include (version "x.y.z")');
  }

  return schema;
}

export function compileMeTTaSchemas(sources: Record<string, string>): Record<string, RuntimeSchema> {
  const compiled: Record<string, RuntimeSchema> = {};
  for (const [version, source] of Object.entries(sources)) {
    const runtimeSchema = compileMeTTaSchema(source);
    if (runtimeSchema.version !== version) {
      throw new Error(
        `Schema source key/version mismatch: key='${version}' but schema declares '${runtimeSchema.version}'`,
      );
    }
    compiled[version] = runtimeSchema;
  }
  return compiled;
}
