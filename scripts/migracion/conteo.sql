-- Filas por tabla del esquema public, en orden alfabético.
-- Se corre igual en la base actual y en la de Azure para comparar.
SELECT format('SELECT %L || ''|'' || count(*) FROM public.%I', table_name, table_name)
FROM information_schema.tables
WHERE table_schema = 'public' AND table_type = 'BASE TABLE'
ORDER BY table_name
\gexec
