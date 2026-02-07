from odoo import models, fields, api
from datetime import timedelta, datetime
from odoo.exceptions import ValidationError

class CrmLead(models.Model):
    _inherit = 'crm.lead'

    @api.model_create_multi
    def create(self, vals):

        for val in vals:
            counselor = self.get_final_assignment(val)
            # raise ValidationError("Counselor: %s" % counselor)
            if counselor:
                val['user_id'] = counselor
        leads = super(CrmLead, self).create(vals)   
        return leads
    
    def time_to_float(self, t):
        return t.hour + t.minute/60.0 + t.second/3600.0
    
    def get_final_assignment(self, val):
        now = fields.Datetime.now()
        now = fields.Datetime.context_timestamp(self.env.user, now)
        today = now.strftime("%A")
        date = now.date()
        time = now.time()
        time_float = self.time_to_float(time)
        
        
        available_program_assignments = self.env['counselor.program.assignment'].search([
            ('effective_from', '<=', date),
            ('effective_to', '>=', date),
            ('is_active', '=', True),
            ('program_id', '=', val['programme_name']),
            ('assignment_type', 'in', ['handling', 'backup'])
        ])

        valid_assignments = []
        for assignment in available_program_assignments:
            counselor = assignment.counselor_id
            user = assignment.user_id
            roster = self.env['counselor.roster'].search([
                ('counselor_id', '=', counselor.id),
                ('effective_date_from', '<=', date),
                ('effective_date_to', '>=', date),
                ('state', '=', 'active')
            ], limit=1)

            if not roster:
                continue  

            date_start = fields.Datetime.to_datetime(date)
            date_end = date_start + timedelta(days=1)

            same_day_leads = self.env['crm.lead'].search_count([
                ('user_id', '=', user.id),
                ('create_date', '>=', date_start),
                ('create_date', '<', date_end),
            ])
            available, checked = True, False

            for change_line in roster.change_line_ids.filtered(lambda l: l.specific_date == date):
                checked = True
                if (
                    not change_line.is_working_day
                    or time_float < change_line.shift_start
                    or time_float > change_line.shift_end
                    or same_day_leads >= change_line.capacity
                ):
                    available = False
                    break

            if available and not checked:
                for roster_line in roster.roster_line_ids.filtered(lambda l: l.day_of_week == today):
                    if (
                        not roster_line.is_working_day
                        or time_float < roster_line.shift_start
                        or time_float > roster_line.shift_end
                        or same_day_leads >= roster_line.capacity
                    ):
                        available = False
                        break

            if available:
                valid_assignments.append(assignment)

        if any(a.assignment_type == 'handling' for a in valid_assignments):
            valid_assignments = [a for a in valid_assignments if a.assignment_type != 'backup']

        if valid_assignments:
            min_priority = min(a.priority_order for a in valid_assignments)
            valid_assignments = [a for a in valid_assignments if a.priority_order == min_priority]

        if len(valid_assignments) > 1:
            expertise_order = {"expert": 0, "intermediate": 1, "basic": 2}
            min_expertise = min(expertise_order[a.expertise_level] for a in valid_assignments)
            valid_assignments = [a for a in valid_assignments if expertise_order[a.expertise_level] == min_expertise]

        if len(valid_assignments) > 1:
            assignment_leads_count = {
            a: self.env['crm.lead'].search_count([
                ('user_id', '=', a.user_id.id),
                ('create_date', '>=', date_start),
                ('create_date', '<', date_end),
            ])
            for a in valid_assignments
        }
            min_leads = min(assignment_leads_count.values())
            valid_assignments = [a for a, count in assignment_leads_count.items() if count == min_leads]

        final_assignment = valid_assignments[0] if valid_assignments else None
        # raise ValidationError("Final Assignment: %s" % final_assignment)
        return final_assignment.user_id.id if final_assignment else None



                        



            
