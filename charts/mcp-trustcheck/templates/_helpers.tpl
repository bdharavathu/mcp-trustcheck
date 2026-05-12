{{/*
Common labels applied to every resource the chart ships.
*/}}
{{- define "mcp-trustcheck.labels" -}}
app.kubernetes.io/managed-by: {{ .Release.Service }}
app.kubernetes.io/instance: {{ .Release.Name }}
app.kubernetes.io/part-of: mcp-trustcheck
helm.sh/chart: {{ .Chart.Name }}-{{ .Chart.Version }}
{{- end }}

{{/*
Resolve effective namespace — chart values.namespace, or the release namespace,
or "default" as a last resort.
*/}}
{{- define "mcp-trustcheck.namespace" -}}
{{- default .Release.Namespace .Values.namespace | default "default" -}}
{{- end }}
