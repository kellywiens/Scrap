/*-----------------------------------------------------------------------------
Purpose: set AcceptanceStatus to Provided for all documents related to a job.
Set t_JobId before running. Run in a dedicated session: this script rolls back
any pending work and commits the updates.
-----------------------------------------------------------------------------*/
declare
  t_JobId api.pkg_Definition.udt_id := 104559415;
  t_DocumentCount pls_integer := 0;
begin
  api.pkg_LogicalTransactionUpdate.ResetTransaction();
  rollback;

  if t_JobId is null then
    raise_application_error(-20001, 'Set t_JobId before running this script.');
  end if;

  for t_Document in (
    select objectid
    from query.d_CP_ApplicationDocument
    where objectid in (
      select ApplicationDocumentId
      from query.r_BL_ApplicationAppDocument
      where ApplicationJobId = t_JobId
    )
  ) loop
    api.pkg_ColumnUpdate.SetValue(t_Document.objectid, 'AcceptanceStatus', 'Provided');
    t_DocumentCount := t_DocumentCount + 1;
  end loop;

  if t_DocumentCount = 0 then
    raise_application_error(-20002, 'No application documents found for the specified job.');
  end if;

  api.pkg_LogicalTransactionUpdate.EndTransaction();
  commit;

exception
  when others then
    api.pkg_LogicalTransactionUpdate.ResetTransaction();
    rollback;
    raise;
end;
/
