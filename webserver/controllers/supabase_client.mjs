import { createClient } from '@supabase/supabase-js'

const SUPABASE_URL = process.env.SUPABASE_URL;
const SUPABASE_KEY = process.env.SUPABASE_KEY;


/**
 * @param {string | undefined} str
 */
function nullify(str) {
    if(str == undefined) return null
    if(str.length == 0) return null

    return str
}

const supabase_client =  nullify(SUPABASE_URL) != null && nullify(SUPABASE_KEY) != null
                            ? 
                            // Create a single supabase client for interacting with your database
                                createClient(SUPABASE_URL, SUPABASE_KEY)
                            :
                                undefined

export default supabase_client