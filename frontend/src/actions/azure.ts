"use server";

import {
  BlobServiceClient,
  generateBlobSASQueryParameters,
  BlobSASPermissions,
  StorageSharedKeyCredential,
} from "@azure/storage-blob";
import { createClient } from "@/lib/supabase/server";

const EXTENSIONES = ["pdf", "docx"] as const;
export type ExtensionContrato = (typeof EXTENSIONES)[number];

/**
 * Genera una URL firmada (SAS Token) para subir un contrato directamente a Azure Blob Storage.
 * La ruta la arma el servidor con el usuario de la sesión (contratos/{usuario}/{uuid}.{ext}),
 * así nadie puede escribir en la carpeta de otro usuario.
 * Expira en 10 minutos y solo tiene permisos de escritura ('w').
 */
export async function generateUploadUrl(extension: ExtensionContrato) {
  if (!EXTENSIONES.includes(extension)) {
    throw new Error("Solo se aceptan contratos en PDF o DOCX.");
  }

  const supabase = await createClient();
  const { data: { user } } = await supabase.auth.getUser();
  if (!user) {
    throw new Error("Debes iniciar sesión para subir un contrato.");
  }

  const accountName = process.env.AZURE_STORAGE_ACCOUNT_NAME;
  const accountKey = process.env.AZURE_STORAGE_ACCOUNT_KEY;
  const containerName = process.env.AZURE_STORAGE_CONTAINER_NAME;

  if (!accountName || !accountKey || !containerName) {
    throw new Error("Faltan variables de entorno de Azure Storage.");
  }

  const blobServiceClient = BlobServiceClient.fromConnectionString(
    `DefaultEndpointsProtocol=https;AccountName=${accountName};AccountKey=${accountKey};EndpointSuffix=core.windows.net`
  );

  const fileName = `contratos/${user.id}/${crypto.randomUUID()}.${extension}`;
  const blobClient = blobServiceClient.getContainerClient(containerName).getBlockBlobClient(fileName);

  const expiresOn = new Date();
  expiresOn.setMinutes(expiresOn.getMinutes() + 10);

  const sasToken = generateBlobSASQueryParameters(
    {
      containerName,
      blobName: fileName,
      permissions: BlobSASPermissions.parse("w"), // Solo escritura
      expiresOn,
    },
    blobServiceClient.credential as StorageSharedKeyCredential
  ).toString();

  // La URL pública base (sin el token) para pasársela al backend después
  const publicUrl = blobClient.url;

  // La URL completa para el fetch PUT desde el frontend
  const uploadUrl = `${publicUrl}?${sasToken}`;

  return { uploadUrl, publicUrl };
}
