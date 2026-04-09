export type PrimitiveSchemaType = 'string' | 'number' | 'boolean';

export interface RuntimeSchemaField {
  name: string;
  type: PrimitiveSchemaType;
  required: boolean;
  label?: string;
  description?: string;
  secret?: boolean;
  defaultValue?: unknown;
  enum?: Array<string | number | boolean>;
  min?: number;
  max?: number;
}

export interface RuntimeSchema {
  version: string;
  title?: string;
  description?: string;
  fields: RuntimeSchemaField[];
}
