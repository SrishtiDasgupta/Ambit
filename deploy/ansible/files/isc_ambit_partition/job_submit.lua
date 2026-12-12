-- Partition access is enforced by Slurm accounting associations.
-- This policy changes defaults and validates required nodes for one study UID.
local study_uid = 39200065

local function validate_nodes(nodes)
    if nodes == nil or nodes == "" then
        return slurm.SUCCESS
    end

    -- Expand bracket forms bounded to the four real node suffixes.
    local expanded = nodes:gsub("white%-lion%-node%[([^%[%]]+)%]", function(group)
        local members = {}
        for item in (group .. ","):gmatch("([^,]*),") do
            local first, last = item:match("^([1-4])%-([1-4])$")
            if item:match("^[1-4]$") then
                first, last = item, item
            end
            if not first or tonumber(first) > tonumber(last) then
                return "invalid"
            end
            for n = tonumber(first), tonumber(last) do
                members[#members + 1] = "white-lion-node" .. n
            end
        end
        return table.concat(members, ",")
    end)
    for name in (expanded .. ","):gmatch("([^,]*),") do
        if not name:match("^white%-lion%-node[1-4]$") then
            slurm.log_user("A required node is not in partition ambit. Use white-lion-node[1-4].")
            return slurm.ERROR
        end
    end
    return slurm.SUCCESS
end

function slurm_job_submit(job_desc, part_list, submit_uid)
    if submit_uid ~= study_uid then
        return slurm.SUCCESS
    end
    if job_desc.partition == nil or job_desc.partition == "" then
        job_desc.partition = "ambit"
    end
    if job_desc.partition == "ambit" then
        local part = part_list["ambit"]
        if part then
            local requested = job_desc.time_limit
            local assigned = requested
            if requested == nil or requested == slurm.NO_VAL then
                assigned = part.default_time
                if assigned == nil or assigned == slurm.NO_VAL then
                    assigned = part.max_time
                end
                job_desc.time_limit = assigned
            end
            local receipt = string.format("ambit-time=%s,%s,%s", tostring(requested),
                                          tostring(assigned), tostring(part.max_time))
            job_desc.admin_comment = (job_desc.admin_comment or "") .. " " .. receipt
        end
    end
    return validate_nodes(job_desc.req_nodes)
end

function slurm_job_modify(job_desc, job_ptr, part_list, modify_uid)
    if modify_uid == study_uid then
        return validate_nodes(job_desc.req_nodes)
    end
    return slurm.SUCCESS
end

return slurm.SUCCESS
